"""Keyword catalogue mapping free-text mentions to canonical resource types.

Extend this as your organization's design vocabulary grows.
"""

RESOURCE_KEYWORDS: dict[str, list[str]] = {
    "s3": [r"\bs3\b", r"object storage", r"\bbucket"],
    "rds": [r"\brds\b", r"aurora", r"postgres(ql)?", r"mysql", r"relational database"],
    "dynamodb": [r"dynamo\s?db"],
    "lambda": [r"\blambda\b", r"serverless function"],
    "ec2": [r"\bec2\b", r"virtual machine", r"\binstances?\b"],
    "ecs": [r"\becs\b", r"fargate"],
    "eks": [r"\beks\b", r"kubernetes"],
    "api_gateway": [r"api gateway"],
    "alb": [r"\balb\b", r"load balancer", r"\belb\b"],
    "cloudfront": [r"cloudfront", r"\bcdn\b"],
    "sqs": [r"\bsqs\b", r"message queue"],
    "sns": [r"\bsns\b"],
    "eventbridge": [r"eventbridge"],
    "kinesis": [r"kinesis"],
    "elasticache": [r"elasticache", r"redis", r"memcached"],
    "vpc": [r"\bvpc\b", r"subnet"],
    "iam": [r"\biam\b", r"\brole[s]?\b"],
    "kms": [r"\bkms\b"],
    "cognito": [r"cognito"],
    "waf": [r"\bwaf\b"],
    "cloudwatch": [r"cloudwatch"],
    "secrets_manager": [r"secrets manager"],
}

GOAL_HEADINGS = ("goal", "objective", "requirement", "nfr", "non-functional", "success criteria")
PARAM_HEADINGS = ("parameter", "constraint", "environment", "overview", "summary")

# Classification levels a design may declare. Which of them may be sent to an
# LLM provider is decided by config/llm-policy.yaml, not here.
CLASSIFICATIONS = ("public", "synthetic", "internal", "confidential", "restricted")
