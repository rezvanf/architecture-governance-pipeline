# <Service or change name>

<!--
How to use this template
- Copy it, fill it in, then check it: uv run govern ingest my-design.md --strict
- Text inside comment markers like this one is guidance. The parser ignores it, so you can leave it or delete it.
- Keep the headings. The parser finds the overview fields, data flows and goals by heading name.
- Write in sentences. A requirement only counts if the text states it: "RDS runs Multi-AZ" is found, a diagram is not.
- Synthetic data only. Never paste real account IDs, hostnames, customer data or production designs.
- Replace every <placeholder>. --strict fails while any are left.
-->

## Overview

- **Classification:** <public | synthetic | internal | confidential | restricted>
- **Environment:** <dev | test | production>
- **Region:** <AWS Region>
- **Owner:** <owning team>
- **Status:** <draft | in review | approved>
- **Expected load:** <peak requests per second, users or data volume>

<Two or three sentences: what the system does, who uses it and why it is changing.>

## Components

<!--
One bullet per AWS service, using its real name (Amazon RDS for PostgreSQL, S3, ECS on Fargate,
Application Load Balancer, API Gateway, Lambda, SQS, ElastiCache, CloudFront, KMS, CloudWatch).
Rules are chosen by the services the parser recognises: a service that isn't named isn't checked.
-->

- <AWS service: what it is used for>

## Data Flows

<!--
One flow per line: Source -> Target: what moves and how it is protected.
Chains are fine: Customer -> CloudFront -> ALB -> ECS: order submission over HTTPS
-->

- <Source -> Target: what data, over what protocol>

## Goals

<!-- Measurable outcomes: availability, latency, RPO and RTO, throughput. One bullet each. -->

- <measurable goal>

## Security

<!--
State: encryption at rest (which KMS keys) and in transit (TLS), S3 Block Public Access or
CloudFront origin access control, IAM least privilege, where secrets are stored.
-->

## Reliability

<!-- State: Multi-AZ or standby, backups or point-in-time recovery and retention, RPO and RTO, failure handling. -->

## Operations

<!-- State: CloudWatch logging, metrics and alarms, tracing, runbooks, who is paged. -->

## Performance

<!-- State: caching (ElastiCache, CloudFront CDN), scaling approach, load assumptions. -->

## Cost

<!-- State: the CostCentre tag value, sizing, scaling limits, expected monthly cost. -->

## Exceptions

<!--
Anything deliberately not done, with the reason. Write it as a plain statement, e.g.
"Multi-AZ is not required because this is a dev-only workload."
govern analyze then reports it as an explicit decision (negated), quoting this sentence,
instead of reporting the requirement as missing. Write "None." if there are none.
-->
