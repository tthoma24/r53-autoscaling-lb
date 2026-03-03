#! /usr/bin/env python3

'''
Problem description: We have a need to load balance UDP traffic, but the infrastructure automation software we use
to create load balancers doesn't support creating a UDP loadbalancer yet. We decided the best method to solve our
problem was to create a DNS entry in Route53 and have the clients choose one of several IP addresses from that DNS
record, and send traffic directly to the chosen instance. The instances are in an autoscaling group, and all have
the same tag. Since this is an autoscaling group, and instances can come and go, we'll be running this script every
time an autoscaling event happens, and/or on a schedule.

We'd like you to write something that automatically queries the EC2 API, finds the IP address of the instances that
have 'sre-candidate' in the Name tag, and pushes those IPs to the Route53 Zone provided. The DNS name should be 'udp.$[domain_name].
'''

# Code Source: https://medium.com/@darneledwards/automating-dns-updates-in-aws-route-53-for-auto-scaling-groups-dc2473de04d3
# Code Source: https://blog.miyuru.lk/route53-autoscaling-lambda-ddns/
# AWS autoscale docs: https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-event-reference.html

import os
import boto3
from botocore.exceptions import ClientError
import json
import logging

# Initialize the AWS API clients, assuming us-east-2 single region based on given info
try:
    r53client = boto3.client('route53')
except ClientError as e:
    logger.error(f"Failed to initalize Boto Route53 Client: {e}")
    raise
try:
    ec2client = boto3.client('ec2', region_name='us-east-2')
except ClientError as e:
    logger.error(f"Failed to initalize Boto EC2 Client: {e}")
    raise
try:
    asgclient = boto3.client('autoscaling', region_name='us-east-2')
except ClientError as e:
    logger.error(f"Failed to initalize Boto AutoScaling Client: {e}")
    raise

# Env vars
HostedZone = os.getenv('HOSTED_ZONEID')
ASGtoDNS = json.loads(os.getenv('ASG_TO_DNS', '{}'))
PlaceholderIP = 0.0.0.0
# Logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    detail = event.get('detail', {})
    instance_id = detail.get('instance-id')
    # Look for both an EC2 instance state and a ASG Lifecycle Transition message
    state = detail.get('state') or detail.get('LifecycleTransition', '')

    if not instance_id or not state:
        logger.error("Missing required fields in event detail.")
        return

    # Lifecycle Events have a different state message, set asg_state to account for this
    # https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-event-reference.html
    if 'autoscaling:EC2_INSTANCE_LAUNCHING' in state:
        event_state = 'running'
    elif 'autoscaling:EC2_INSTANCE_TERMINATING' in state:
        event_state = 'shutting-down'
    if state in ['running', 'shutting-down']:
        event_state = state
    else:
        logger.info(f"Ignoring unknown state: {state}")
        return

    asg_name, private_ip = get_instance_details(instance_id)
    if asg_name not in ASGtoDNS:
        logger.info(f"ASG {asg_name} not in DNS mapping. Skipping.")
        return
    if asg_name in ASGtoDNS:
        dns_name = ASGtoDNS[asg_name]
        if event_state == 'running' and private_ip:
                update_route53_record(dns_name, private_ip, action="ADD")
        elif state == 'shutting-down':
                # Since events are best-effort, check the full set of healthy IPs directly from the ASG
                healthy_ips = get_all_healthy_asg_ips(asg_name, exclude_instance_id=instance_id)
                sync_route53_record(dns_name, healthy_ips)
        else:
            logger.info(f"Could not determine ASG for instance {instance_id}. Skipping...")
            return

def get_instance_details(instance_id):
    try:
        response = ec2client.describe_instances(InstanceIds=[instance_id])
        instance = response['Reservations'][0]['Instances'][0]
        asg_name = next(
            (tag['Value'] for tag in instance.get('Tags', []) if tag['Key'] == 'aws:autoscaling:groupName'),
            None
        )
        private_ip = instance.get('PrivateIpAddress')
        return asg_name, private_ip
    except Exception as e:
        logger.error(f"Error getting details for instance {instance_id}: {e}")
        return None, None

def get_healthy_asg_instances(asg_name, exclude_instance_id=None):
    # Return the private IPs of InService EC2 instances in the Autoscaling group
    # Exclude instances that are terminating
    try:
        response = asgclient.describe_auto_scaling_groups(AutoScalingGroupNames=[asg_name]
        asg = response['AutoScalingGroups'][0]
        instance_ids = [
            member['instanceId']
            for member in asg['Instances']
            if member['LifecycleState'] == 'InService' and member['InstanceId'] != exclude_instance_id
        ]
        if not instance_ids:
            return []
        ec2desc = ec2client.describe_instances(InstanceIds=instance_ids)
        ips = [
            inst['PrivateIpAddress']
            for res in ec2desc['Reservations']
            for inst in res['Instances']
            if inst.get('PrivateIpAddress')
        ]
        return ips
    except Exception as e:
    logger.error(f"Error fetching IPs for ASG {asg_name}: {e}")
    return []

def update_route53_record(dns_name, ip_address, action):
    try:
        current_records = r53client.list_resource_record_sets(
            HostedZoneId=HostedZone,
            StartRecordName=dns_name,
            StartRecordType="A",
            MaxItems="1"
        )

        resource_records = []
        if current_records['ResourceRecordSets']:
            record_set = current_records['ResourceRecordSets'][0]
            resource_records = [r['Value'] for r in record_set['ResourceRecords']]

        if action == "ADD":
            if PlaceholderIP in resource_records:
                resource_records.remove(PlaceholderIP)
            if ip_address not in resource_records:
                resource_records.append(ip_address)
        elif action == "REMOVE":
            if ip_address in resource_records:
                resource_records.remove(ip_address)

        if not resource_records:
            resource_records = [PlaceholderIP]

        change_batch = {
            'Changes': [{
                'Action': "UPSERT",
                'ResourceRecordSet': {
                    'Name': dns_name,
                    'Type': 'A',
                    'TTL': 60,
                    'ResourceRecords': [{'Value': ip} for ip in resource_records],
                },
            }],
        }

        r53client.change_resource_record_sets(
            HostedZoneId=HostedZone,
            ChangeBatch=change_batch
        )
        logger.info(f"Updated DNS record {dns_name} with IPs: {resource_records}")
    except Exception as e:
        logger.error(f"Error updating DNS record {dns_name}: {e}")

def sync_route53_record(dns_name, ip_list):
    resource_records = ip_list if ip_list else [PlaceholderIP]
    try:
            change_batch = {
            'Changes': [{
                'Action': "UPSERT",
                'ResourceRecordSet': {
                    'Name': dns_name,
                    'Type': 'A',
                    'TTL': 60,
                    'ResourceRecords': [{'Value': ip} for ip in ip_list],
                },
            }],
        }
        r53client.change_resource_record_sets(
            HostedZoneId=HostedZone,
            ChangeBatch=change_batch
        )
        logger.info(f"Successfully synced DNS record {dns_name} with IPs: {ip_list}")
    except Exception as e:
        logger.error(f"Error syncing DNS record {dns_name}: {e}")
