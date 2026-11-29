# Order Processing Service

## Overview

- **Classification:** synthetic
- **Environment:** production
- **Region:** eu-west-2
- **Owner:** payments-platform
- **Expected load:** 500 requests/second peak

Customers place orders through a public REST API. Orders are stored in a PostgreSQL
database on Amazon RDS, and invoices are written to an S3 bucket. All data stores are
encrypted with KMS customer-managed keys.

## Data Flows

- Customer -> API Gateway -> Lambda: order submission over HTTPS
- Lambda -> RDS: persist order
- Lambda -> SQS -> Lambda: asynchronous invoice generation
- Lambda -> S3: store invoice PDF

## Goals

- 99.9% monthly availability
- p95 API latency under 300 ms
- Recovery point objective of 15 minutes using automated backups

## Operations

Logs and metrics go to CloudWatch with alarms on error rate and queue depth.
