#! /usr/bin/env python3

# Problem description: We have a need to load balance UDP traffic, but the infrastructure automation software we use
# to create load balancers doesn't support creating a UDP loadbalancer yet. We decided the best method to solve our
# problem was to create a DNS entry in Route53 and have the clients choose one of several IP addresses from that DNS
# record, and send traffic directly to the chosen instance. The instances are in an autoscaling group, and all have
# the same tag. Since this is an autoscaling group, and instances can come and go, we'll be running this script every
# time an autoscaling event happens, and/or on a schedule.

# We'd like you to write something that automatically queries the EC2 API, finds the IP address of the instances that
# have 'sre-candidate' in the Name tag, and pushes those IPs to the Route53 Zone provided. The DNS name should be 'udp.$[domain_name].

import os
import boto3
from botocore.exceptions import ClientError
import json
import logging

# Initialize the EC2 and Route53 clients, assuming us-east-2 single region based on given info
try:
    r53client = boto3.client('route53')
except ClientError as e:
    print e.response['Error']['Message']
    sys.exit(1)
try:
    ec2client = boto3.client('ec2', region_name='us-east-2')
except ClientError as e:
    print e.response['Error']['Message']
    sys.exit(1)
# Question: Do we get an EC2 autoscaling group, or just the tag name as our given info?
# asgclient = boto3.client('autoscaling', region_name='us-east-2')

# Env vars
HostedZone = os.getenv('HOSTED_ZONEID')
HostName = os.getenv('LB_HOSTNAME')

# Logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# We'll probably run this as a Lambda, so define a lambda helper func here

# Get active instances func:
# Assuming we're not using the ASG but based on EC2 tag name:
# Query the EC2 API, find internal IP of instances with sre-candidate in the Name tag
# Add those to an array

# Route 53 update func:
# ChangeRecordSet based on the list of active IPs

# Print a response and some logging info
# Error handling if the update can't be made, credentials, etc.
