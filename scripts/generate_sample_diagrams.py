#!/usr/bin/env python3
"""Generate architecture diagrams (SVG and PNG) for all sample documents.

Produces clean, publication-grade enterprise architecture diagrams for each
sample in data/input-documents/samples/.
"""

import html
import subprocess
from pathlib import Path

_SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "input-documents" / "samples"


def _svg_template(title: str, subtitle: str, width: int, height: int, content: str) -> str:
    safe_title = html.escape(title, quote=False)
    safe_subtitle = html.escape(subtitle, quote=False)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <defs>
    <style>
      .bg {{ fill: #0f172a; }}
      .title {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 22px; font-weight: 700; fill: #ffffff; }}
      .subtitle {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 400; fill: #94a3b8; }}
      .tier-box {{ fill: #1e293b; stroke: #334155; stroke-width: 1.5; rx: 10px; }}
      .tier-label {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 12px; font-weight: 700; fill: #60a5fa; letter-spacing: 0.05em; text-transform: uppercase; }}
      .node-card {{ fill: #1e293b; stroke: #475569; stroke-width: 1.2; rx: 8px; filter: drop-shadow(0 2px 4px rgba(0,0,0,0.3)); }}
      .node-card-active {{ fill: #1e3a5f; stroke: #38bdf8; stroke-width: 1.5; rx: 8px; }}
      .node-card-warn {{ fill: #3b2a1a; stroke: #f59e0b; stroke-width: 1.5; rx: 8px; }}
      .node-card-danger {{ fill: #3f1d1d; stroke: #ef4444; stroke-width: 1.5; rx: 8px; }}
      .node-title {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 600; fill: #f8fafc; }}
      .node-desc {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 10px; font-weight: 400; fill: #94a3b8; }}
      .node-badge {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 9px; font-weight: 700; fill: #38bdf8; }}
      .node-badge-warn {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 9px; font-weight: 700; fill: #fbbf24; }}
      .node-badge-danger {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 9px; font-weight: 700; fill: #f87171; }}
      .node-badge-green {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; font-size: 9px; font-weight: 700; fill: #4ade80; }}
      .edge {{ stroke: #64748b; stroke-width: 1.5; fill: none; stroke-dasharray: 4, 3; }}
      .edge-solid {{ stroke: #38bdf8; stroke-width: 1.8; fill: none; }}
      .edge-warn {{ stroke: #f59e0b; stroke-width: 1.8; fill: none; }}
      .arrow {{ fill: #38bdf8; }}
      .arrow-gray {{ fill: #64748b; }}
      .arrow-warn {{ fill: #f59e0b; }}
    </style>
    <marker id="arrow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" class="arrow" />
    </marker>
    <marker id="arrow-gray" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" class="arrow-gray" />
    </marker>
    <marker id="arrow-warn" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" class="arrow-warn" />
    </marker>
  </defs>

  <rect width="{width}" height="{height}" class="bg" rx="12" />

  <!-- Header Banner -->
  <g transform="translate(30, 40)">
    <text class="title">{safe_title}</text>
    <text y="24" class="subtitle">{safe_subtitle}</text>
  </g>

  <!-- Diagram Content -->
  {content}
</svg>"""


def generate_retail_svg() -> str:
    """gcp-retail-platform-waf-aligned.html"""
    content = """
    <!-- Tier 1: Ingress & Security -->
    <rect x="30" y="85" width="200" height="420" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Edge &amp; Security</text>

    <g transform="translate(45, 130)">
      <rect width="170" height="60" class="node-card" />
      <text x="12" y="24" class="node-title">External Clients</text>
      <text x="12" y="42" class="node-desc">Web &amp; Mobile Traffic</text>
    </g>

    <g transform="translate(45, 210)">
      <rect width="170" height="70" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">GCP SECURITY</text>
      <text x="12" y="40" class="node-title">Cloud Armor WAF</text>
      <text x="12" y="56" class="node-desc">DDoS &amp; OWASP Top 10</text>
    </g>

    <g transform="translate(45, 300)">
      <rect width="170" height="85" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">GCP NETWORKING</text>
      <text x="12" y="40" class="node-title">Global External ALB</text>
      <text x="12" y="56" class="node-desc">Anycast IP &amp; SSL Offload</text>
      <text x="12" y="72" class="node-desc">Multi-Region Routing</text>
    </g>

    <g transform="translate(45, 405)">
      <rect width="170" height="65" class="node-card" />
      <text x="12" y="22" class="node-badge">GCP EDGE</text>
      <text x="12" y="40" class="node-title">Cloud CDN</text>
      <text x="12" y="56" class="node-desc">Static Asset Caching</text>
    </g>

    <!-- Tier 2: Microservices Compute -->
    <rect x="260" y="85" width="310" height="420" class="tier-box" />
    <text x="275" y="112" class="tier-label">2. Dual-Region GKE Compute</text>

    <!-- Region us-central1 -->
    <g transform="translate(275, 130)">
      <rect width="280" height="150" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGION: us-central1 (Primary)</text>
      <text x="12" y="44" class="node-title">GKE Autopilot Cluster</text>
      <text x="12" y="64" class="node-desc">• Order &amp; Catalog Microservices</text>
      <text x="12" y="82" class="node-desc">• Workload Identity &amp; NetworkPolicies</text>
      <text x="12" y="100" class="node-desc">• Horizontal Pod Autoscaler (HPA)</text>
      <text x="12" y="118" class="node-desc">• Private Endpoints / Shielded Nodes</text>
    </g>

    <!-- Region europe-west1 -->
    <g transform="translate(275, 305)">
      <rect width="280" height="150" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGION: europe-west1 (Failover/Active)</text>
      <text x="12" y="44" class="node-title">GKE Autopilot Cluster</text>
      <text x="12" y="64" class="node-desc">• Cart &amp; Payment Microservices</text>
      <text x="12" y="82" class="node-desc">• Multi-zone high availability</text>
      <text x="12" y="100" class="node-desc">• Zero-downtime rolling deploys</text>
      <text x="12" y="118" class="node-desc">• Managed Istio Service Mesh</text>
    </g>

    <!-- Tier 3: Data & Cache Tier -->
    <rect x="600" y="85" width="260" height="420" class="tier-box" />
    <text x="615" y="112" class="tier-label">3. Resilient Data Tier</text>

    <g transform="translate(615, 130)">
      <rect width="230" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">99.999% SLA STORAGE</text>
      <text x="12" y="42" class="node-title">Cloud Spanner (nam-eur-asia1)</text>
      <text x="12" y="60" class="node-desc">Multi-region distributed SQL</text>
      <text x="12" y="78" class="node-desc">Strong global consistency</text>
    </g>

    <g transform="translate(615, 245)">
      <rect width="230" height="75" class="node-card" />
      <text x="12" y="22" class="node-badge">CACHE</text>
      <text x="12" y="42" class="node-title">Memorystore for Redis</text>
      <text x="12" y="60" class="node-desc">Sub-millisecond Session &amp; Cart State</text>
    </g>

    <g transform="translate(615, 340)">
      <rect width="230" height="75" class="node-card" />
      <text x="12" y="22" class="node-badge">EVENT BUS</text>
      <text x="12" y="42" class="node-title">Cloud Pub/Sub</text>
      <text x="12" y="60" class="node-desc">At-least-once message delivery</text>
    </g>

    <g transform="translate(615, 435)">
      <rect width="230" height="55" class="node-card" />
      <text x="12" y="22" class="node-badge">OBJECT STORE</text>
      <text x="12" y="42" class="node-title">Cloud Storage (Dual-Region)</text>
    </g>

    <!-- Tier 4: Analytics & AI -->
    <rect x="890" y="85" width="220" height="420" class="tier-box" />
    <text x="905" y="112" class="tier-label">4. Analytics &amp; AI</text>

    <g transform="translate(905, 140)">
      <rect width="190" height="85" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">DATA WAREHOUSE</text>
      <text x="12" y="42" class="node-title">BigQuery</text>
      <text x="12" y="60" class="node-desc">Partitioned tables &amp; slot autoscaling</text>
      <text x="12" y="75" class="node-desc">Real-time revenue telemetry</text>
    </g>

    <g transform="translate(905, 255)">
      <rect width="190" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">AI / ML PERSPECTIVE</text>
      <text x="12" y="42" class="node-title">Vertex AI</text>
      <text x="12" y="60" class="node-desc">Product recommendations</text>
      <text x="12" y="76" class="node-desc">Feature store &amp; Model monitoring</text>
    </g>

    <!-- Connectors -->
    <path d="M 130 190 L 130 210" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 130 280 L 130 300" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 215 342 L 275 205" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 215 342 L 275 380" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 555 205 L 615 177" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 555 205 L 615 282" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 555 380 L 615 377" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 845 377 L 905 182" class="edge" marker-end="url(#arrow-gray)" />
    <path d="M 845 377 L 905 302" class="edge" marker-end="url(#arrow-gray)" />
    """
    return _svg_template(
        "Global Retail E-Commerce Platform - Google Cloud Architecture",
        "Topology: Multi-Region Active-Active Microservices, Distributed SQL & Low-Latency Caching",
        1140, 530, content
    )


def generate_analytics_svg() -> str:
    """gcp-analytics-pipeline-security-reliability-gaps.html"""
    content = """
    <!-- Ingestion Tier -->
    <rect x="30" y="85" width="220" height="380" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Data Sources</text>

    <g transform="translate(45, 140)">
      <rect width="190" height="70" class="node-card" />
      <text x="12" y="24" class="node-title">External CRM Export</text>
      <text x="12" y="44" class="node-desc">SFTP Batch Drops (Daily)</text>
    </g>

    <g transform="translate(45, 230)">
      <rect width="190" height="70" class="node-card" />
      <text x="12" y="24" class="node-title">Web Server Logs</text>
      <text x="12" y="44" class="node-desc">Daily Compressed CSVs</text>
    </g>

    <!-- Staging / Storage Tier -->
    <rect x="280" y="85" width="240" height="380" class="tier-box" />
    <text x="295" y="112" class="tier-label">2. Landing Storage Tier</text>

    <g transform="translate(295, 140)">
      <rect width="210" height="160" class="node-card-danger" />
      <text x="12" y="22" class="node-badge-danger">CLOUD STORAGE BUCKET</text>
      <text x="12" y="44" class="node-title">Cloud Storage Landing</text>
      <text x="12" y="66" class="node-desc">• Single Region: us-central1 (No HA)</text>
      <text x="12" y="84" class="node-desc">• Default Encryption (No CMEK)</text>
      <text x="12" y="102" class="node-desc">• Public Access Prevention: OFF</text>
      <text x="12" y="120" class="node-desc">• No Object Versioning or Lifecycle</text>
      <text x="12" y="138" class="node-desc">• Service Account Overprivileged</text>
    </g>

    <!-- Processing Tier -->
    <rect x="550" y="85" width="250" height="380" class="tier-box" />
    <text x="565" y="112" class="tier-label">3. Dataflow Processing</text>

    <g transform="translate(565, 140)">
      <rect width="220" height="160" class="node-card-warn" />
      <text x="12" y="22" class="node-badge-warn">BATCH DATA PIPELINE</text>
      <text x="12" y="44" class="node-title">Cloud Dataflow Jobs</text>
      <text x="12" y="66" class="node-desc">• Nightly Batch Pipeline</text>
      <text x="12" y="84" class="node-desc">• Default Compute Service Account</text>
      <text x="12" y="102" class="node-desc">• No Dead-Letter Queue (DLQ)</text>
      <text x="12" y="120" class="node-desc">• Public IPs on Worker VMs</text>
      <text x="12" y="138" class="node-desc">• Lack of Automated Alerting</text>
    </g>

    <!-- Warehouse & BI Tier -->
    <rect x="830" y="85" width="260" height="380" class="tier-box" />
    <text x="845" y="112" class="tier-label">4. Warehouse &amp; BI</text>

    <g transform="translate(845, 140)">
      <rect width="230" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">ANALYTICS &amp; WAREHOUSE</text>
      <text x="12" y="44" class="node-title">BigQuery Data Warehouse</text>
      <text x="12" y="66" class="node-desc">• Partitioned &amp; Clustered Tables</text>
      <text x="12" y="84" class="node-desc">• Flat-Rate Slot Commitments</text>
      <text x="12" y="102" class="node-desc">• Auto Table Expiration (90 days)</text>
    </g>

    <g transform="translate(845, 280)">
      <rect width="230" height="75" class="node-card" />
      <text x="12" y="22" class="node-badge">REPORTING</text>
      <text x="12" y="42" class="node-title">Looker Studio</text>
      <text x="12" y="60" class="node-desc">Executive Dashboards (Direct Query)</text>
    </g>

    <!-- Connectors -->
    <path d="M 235 175 L 295 220" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 265 L 295 220" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 505 220 L 565 220" class="edge-warn" marker-end="url(#arrow-warn)" />
    <path d="M 785 220 L 845 200" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 960 260 L 960 280" class="edge-solid" marker-end="url(#arrow)" />
    """
    return _svg_template(
        "Customer Analytics Data Pipeline - Google Cloud Architecture",
        "Topology: Single-Region Batch Ingestion, Dataflow Processing & BigQuery Warehouse",
        1120, 490, content
    )


def generate_fraud_svg() -> str:
    """gcp-ml-inference-ops-cost-gaps.html"""
    content = """
    <!-- Ingress Tier -->
    <rect x="30" y="85" width="220" height="380" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Core Banking Ingress</text>

    <g transform="translate(45, 140)">
      <rect width="190" height="70" class="node-card" />
      <text x="12" y="24" class="node-title">Payment Switch</text>
      <text x="12" y="44" class="node-desc">High-Throughput Transactions</text>
    </g>

    <g transform="translate(45, 230)">
      <rect width="190" height="85" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">PRIVATE NETWORKING</text>
      <text x="12" y="42" class="node-title">Internal ALB</text>
      <text x="12" y="60" class="node-desc">Cross-region internal load balancing</text>
      <text x="12" y="75" class="node-desc">Private Google Access</text>
    </g>

    <!-- Microservices Compute Tier -->
    <rect x="280" y="85" width="260" height="380" class="tier-box" />
    <text x="295" y="112" class="tier-label">2. Dual-Region Cloud Run</text>

    <g transform="translate(295, 140)">
      <rect width="230" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGION: europe-west1</text>
      <text x="12" y="42" class="node-title">Cloud Run Fraud Service</text>
      <text x="12" y="62" class="node-desc">• Ingress restricted to internal VPC</text>
      <text x="12" y="80" class="node-desc">• Dedicated Least-Privilege SA</text>
      <text x="12" y="98" class="node-desc">• Min instances: 5 (Warm pools)</text>
    </g>

    <g transform="translate(295, 280)">
      <rect width="230" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGION: europe-west4</text>
      <text x="12" y="42" class="node-title">Cloud Run Fraud Service</text>
      <text x="12" y="62" class="node-desc">• Active-active hot standby</text>
      <text x="12" y="80" class="node-desc">• Automatic zonal redundancy</text>
      <text x="12" y="98" class="node-desc">• High-availability failover</text>
    </g>

    <!-- State & Feature Store Tier -->
    <rect x="570" y="85" width="250" height="380" class="tier-box" />
    <text x="585" y="112" class="tier-label">3. State &amp; Feature Cache</text>

    <g transform="translate(585, 140)">
      <rect width="220" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">LOW LATENCY CACHE</text>
      <text x="12" y="42" class="node-title">Memorystore for Redis</text>
      <text x="12" y="62" class="node-desc">Standard Tier (HA Failover replica)</text>
      <text x="12" y="80" class="node-desc">Sub-5ms account feature lookup</text>
    </g>

    <g transform="translate(585, 260)">
      <rect width="220" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGIONAL HA DATABASE</text>
      <text x="12" y="42" class="node-title">Cloud SQL (PostgreSQL)</text>
      <text x="12" y="62" class="node-desc">Regional HA with standby zone</text>
      <text x="12" y="80" class="node-desc">Automated point-in-time backups</text>
    </g>

    <!-- ML Inference Tier -->
    <rect x="850" y="85" width="260" height="380" class="tier-box" />
    <text x="865" y="112" class="tier-label">4. Vertex AI ML Prediction</text>

    <g transform="translate(865, 140)">
      <rect width="230" height="150" class="node-card-warn" />
      <text x="12" y="22" class="node-badge-warn">GPU PREDICTION ENDPOINT</text>
      <text x="12" y="44" class="node-title">Vertex AI Endpoint</text>
      <text x="12" y="66" class="node-desc">• Dedicated NVIDIA T4 GPU nodes</text>
      <text x="12" y="84" class="node-desc">• Min 4 nodes 24/7 (No scaledown)</text>
      <text x="12" y="102" class="node-desc">• Missing Committed Use Discounts</text>
      <text x="12" y="120" class="node-desc">• No canary model rollouts</text>
      <text x="12" y="138" class="node-desc">• No feature drift detection</text>
    </g>

    <!-- Connectors -->
    <path d="M 140 210 L 140 230" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 272 L 295 200" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 272 L 295 340" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 525 200 L 585 187" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 525 340 L 585 307" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 525 200 L 865 215" class="edge-warn" marker-end="url(#arrow-warn)" />
    """
    return _svg_template(
        "Real-Time Fraud Detection - Google Cloud Architecture",
        "Topology: Multi-Region Low-Latency Cloud Run, High-Availability Database & Vertex AI Inference",
        1140, 490, content
    )


def generate_aws_svg() -> str:
    """aws-serverless-order-processing.html"""
    content = """
    <!-- Edge / Ingress -->
    <rect x="30" y="85" width="220" height="380" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Client &amp; API Ingress</text>

    <g transform="translate(45, 140)">
      <rect width="190" height="70" class="node-card" />
      <text x="12" y="24" class="node-title">Web &amp; Mobile Clients</text>
      <text x="12" y="44" class="node-desc">E-Commerce Checkout</text>
    </g>

    <g transform="translate(45, 230)">
      <rect width="190" height="90" class="node-card-active" />
      <text x="12" y="22" class="node-badge">AWS SERVERLESS</text>
      <text x="12" y="42" class="node-title">Amazon API Gateway</text>
      <text x="12" y="60" class="node-desc">REST API Endpoints</text>
      <text x="12" y="76" class="node-desc">Cognito JWT Authorizer</text>
    </g>

    <!-- Orchestration & Compute -->
    <rect x="280" y="85" width="270" height="380" class="tier-box" />
    <text x="295" y="112" class="tier-label">2. Orchestration &amp; Compute</text>

    <g transform="translate(295, 140)">
      <rect width="240" height="100" class="node-card-active" />
      <text x="12" y="22" class="node-badge">WORKFLOW ENGINE</text>
      <text x="12" y="42" class="node-title">AWS Step Functions</text>
      <text x="12" y="62" class="node-desc">Order State Machine Saga Pattern</text>
      <text x="12" y="80" class="node-desc">Compensation &amp; Retry Logic</text>
    </g>

    <g transform="translate(295, 260)">
      <rect width="240" height="110" class="node-card-active" />
      <text x="12" y="22" class="node-badge">COMPUTE</text>
      <text x="12" y="42" class="node-title">AWS Lambda Functions</text>
      <text x="12" y="62" class="node-desc">• Order Validation Lambda</text>
      <text x="12" y="80" class="node-desc">• Payment Processing Lambda</text>
      <text x="12" y="98" class="node-desc">• Inventory Reservation Lambda</text>
    </g>

    <!-- Storage & Messaging -->
    <rect x="580" y="85" width="260" height="380" class="tier-box" />
    <text x="595" y="112" class="tier-label">3. Storage &amp; Queues</text>

    <g transform="translate(595, 140)">
      <rect width="230" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge">NOSQL DATABASE</text>
      <text x="12" y="42" class="node-title">Amazon DynamoDB</text>
      <text x="12" y="62" class="node-desc">Orders &amp; Payments Tables</text>
      <text x="12" y="80" class="node-desc">On-Demand Capacity &amp; Streams</text>
    </g>

    <g transform="translate(595, 255)">
      <rect width="230" height="85" class="node-card" />
      <text x="12" y="22" class="node-badge">MESSAGE QUEUES</text>
      <text x="12" y="42" class="node-title">Amazon SQS</text>
      <text x="12" y="62" class="node-desc">Dead-Letter Queues (DLQ)</text>
      <text x="12" y="78" class="node-desc">Asynchronous Buffering</text>
    </g>

    <!-- Event Bus & Notifications -->
    <rect x="870" y="85" width="220" height="380" class="tier-box" />
    <text x="885" y="112" class="tier-label">4. Events &amp; Push</text>

    <g transform="translate(885, 140)">
      <rect width="190" height="90" class="node-card" />
      <text x="12" y="22" class="node-badge">EVENT BUS</text>
      <text x="12" y="42" class="node-title">Amazon EventBridge</text>
      <text x="12" y="62" class="node-desc">Decoupled Domain Events</text>
      <text x="12" y="78" class="node-desc">Third-Party Webhooks</text>
    </g>

    <g transform="translate(885, 255)">
      <rect width="190" height="85" class="node-card" />
      <text x="12" y="22" class="node-badge">NOTIFICATIONS</text>
      <text x="12" y="42" class="node-title">Amazon SNS</text>
      <text x="12" y="62" class="node-desc">Customer SMS &amp; Email alerts</text>
    </g>

    <!-- Connectors -->
    <path d="M 140 210 L 140 230" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 275 L 295 190" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 415 240 L 415 260" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 315 L 595 187" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 315 L 595 297" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 825 187 L 885 185" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 825 297 L 885 297" class="edge-solid" marker-end="url(#arrow)" />
    """
    return _svg_template(
        "Serverless Order Processing Architecture (AWS)",
        "Topology: Event-Driven Serverless Order Processing &amp; Saga Orchestration",
        1120, 490, content
    )


def generate_payments_svg() -> str:
    """gcp-payments-platform-checklist-high.html"""
    content = """
    <!-- Edge / Security -->
    <rect x="30" y="85" width="220" height="420" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Edge &amp; API Security</text>

    <g transform="translate(45, 130)">
      <rect width="190" height="60" class="node-card" />
      <text x="12" y="24" class="node-title">Merchant / POS Traffic</text>
      <text x="12" y="42" class="node-desc">PCI-DSS Compliant Channel</text>
    </g>

    <g transform="translate(45, 205)">
      <rect width="190" height="75" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">DDoS / BOT DEFENSE</text>
      <text x="12" y="42" class="node-title">Cloud Armor WAF</text>
      <text x="12" y="58" class="node-desc">Rate limiting &amp; Geo-blocking</text>
    </g>

    <g transform="translate(45, 295)">
      <rect width="190" height="75" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">GLOBAL LOAD BALANCING</text>
      <text x="12" y="42" class="node-title">External ALB</text>
      <text x="12" y="58" class="node-desc">SSL Policies (TLS 1.3 only)</text>
    </g>

    <g transform="translate(45, 385)">
      <rect width="190" height="75" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">API MANAGEMENT</text>
      <text x="12" y="42" class="node-title">Google Apigee</text>
      <text x="12" y="58" class="node-desc">Tokenization &amp; Quota policies</text>
    </g>

    <!-- Microservices Compute -->
    <rect x="280" y="85" width="280" height="420" class="tier-box" />
    <text x="295" y="112" class="tier-label">2. Dual-Region GKE Autopilot</text>

    <g transform="translate(295, 135)">
      <rect width="250" height="150" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">PRIMARY: europe-west1</text>
      <text x="12" y="44" class="node-title">GKE Autopilot Payment Pods</text>
      <text x="12" y="66" class="node-desc">• Authorization &amp; Settlement Services</text>
      <text x="12" y="84" class="node-desc">• Calico NetworkPolicy &amp; mTLS</text>
      <text x="12" y="102" class="node-desc">• KMS-backed Envelope Encryption</text>
      <text x="12" y="120" class="node-desc">• 3 Availability Zones</text>
    </g>

    <g transform="translate(295, 305)">
      <rect width="250" height="150" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">SECONDARY: europe-west4</text>
      <text x="12" y="44" class="node-title">GKE Autopilot Payment Pods</text>
      <text x="12" y="66" class="node-desc">• Hot standby active processing</text>
      <text x="12" y="84" class="node-desc">• Pod Disruption Budgets (PDB)</text>
      <text x="12" y="102" class="node-desc">• Continuous vulnerability scan</text>
      <text x="12" y="120" class="node-desc">• Multi-cluster Services (MCS)</text>
    </g>

    <!-- Data Tier -->
    <rect x="590" y="85" width="260" height="420" class="tier-box" />
    <text x="605" y="112" class="tier-label">3. Global Transaction Ledger</text>

    <g transform="translate(605, 135)">
      <rect width="230" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">DISTRIBUTED SQL 99.999%</text>
      <text x="12" y="44" class="node-title">Cloud Spanner (eur3)</text>
      <text x="12" y="64" class="node-desc">• Multi-region dual-leader ledger</text>
      <text x="12" y="82" class="node-desc">• Strict serializable ACID</text>
      <text x="12" y="100" class="node-desc">• Customer-Managed Keys (CMEK)</text>
    </g>

    <g transform="translate(605, 280)">
      <rect width="230" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">ZERO DATA LOSS</text>
      <text x="12" y="42" class="node-title">Cloud Pub/Sub</text>
      <text x="12" y="62" class="node-desc">Deduplication &amp; dead-letter topics</text>
      <text x="12" y="80" class="node-desc">Guaranteed ordered settlement stream</text>
    </g>

    <!-- AI & Audit -->
    <rect x="880" y="85" width="230" height="420" class="tier-box" />
    <text x="895" y="112" class="tier-label">4. Fraud AI &amp; Audit</text>

    <g transform="translate(895, 135)">
      <rect width="200" height="110" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">ML ACCELERATION</text>
      <text x="12" y="42" class="node-title">Vertex AI (TPU v4)</text>
      <text x="12" y="62" class="node-desc">Sub-10ms Fraud scoring model</text>
      <text x="12" y="80" class="node-desc">Continuous drift monitoring</text>
      <text x="12" y="96" class="node-desc">Automated canary deploys</text>
    </g>

    <g transform="translate(895, 275)">
      <rect width="200" height="100" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">AUDIT &amp; COMPLIANCE</text>
      <text x="12" y="42" class="node-title">BigQuery</text>
      <text x="12" y="62" class="node-desc">Tamper-evident audit log storage</text>
      <text x="12" y="80" class="node-desc">Column-level access control</text>
    </g>

    <!-- Connectors -->
    <path d="M 140 190 L 140 205" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 140 280 L 140 295" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 140 370 L 140 385" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 422 L 295 210" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 422 L 295 380" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 545 210 L 605 195" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 545 380 L 605 327" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 545 210 L 895 190" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 835 327 L 895 325" class="edge-solid" marker-end="url(#arrow)" />
    """
    return _svg_template(
        "Mission-Critical Payments Platform - Google Cloud Architecture",
        "Topology: Dual-Region High-Availability GKE Autopilot, Spanner Ledger &amp; Real-Time Fraud ML",
        1140, 530, content
    )


def generate_learning_svg() -> str:
    """gcp-learning-platform-checklist-upper-medium.html"""
    content = """
    <!-- Edge Tier -->
    <rect x="30" y="85" width="220" height="380" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. Edge &amp; Delivery</text>

    <g transform="translate(45, 140)">
      <rect width="190" height="60" class="node-card" />
      <text x="12" y="24" class="node-title">Students &amp; Instructors</text>
      <text x="12" y="42" class="node-desc">Global Web &amp; App Traffic</text>
    </g>

    <g transform="translate(45, 215)">
      <rect width="190" height="75" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">DDoS PROTECTION</text>
      <text x="12" y="42" class="node-title">Cloud Armor</text>
      <text x="12" y="58" class="node-desc">Standard DDoS Defense</text>
    </g>

    <g transform="translate(45, 305)">
      <rect width="190" height="85" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">CONTENT DELIVERY</text>
      <text x="12" y="42" class="node-title">Global ALB + CDN</text>
      <text x="12" y="60" class="node-desc">Edge Video Caching</text>
      <text x="12" y="76" class="node-desc">Latency-based Routing</text>
    </g>

    <!-- App & Compute -->
    <rect x="280" y="85" width="270" height="380" class="tier-box" />
    <text x="295" y="112" class="tier-label">2. Course Microservices</text>

    <g transform="translate(295, 140)">
      <rect width="240" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">PRIMARY: europe-west1</text>
      <text x="12" y="42" class="node-title">GKE Autopilot Course Pods</text>
      <text x="12" y="62" class="node-desc">• Enrollment &amp; Quizzes Service</text>
      <text x="12" y="80" class="node-desc">• Multi-zone high availability</text>
      <text x="12" y="98" class="node-desc">• Horizontal Pod Autoscaling</text>
    </g>

    <g transform="translate(295, 275)">
      <rect width="240" height="120" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">FAILOVER: europe-west4</text>
      <text x="12" y="42" class="node-title">GKE Autopilot Course Pods</text>
      <text x="12" y="62" class="node-desc">• Read-replica course browsing</text>
      <text x="12" y="80" class="node-desc">• Workload Identity enabled</text>
      <text x="12" y="98" class="node-desc">• Automated health probes</text>
    </g>

    <!-- Database & Storage -->
    <rect x="580" y="85" width="260" height="380" class="tier-box" />
    <text x="595" y="112" class="tier-label">3. Data &amp; Media Storage</text>

    <g transform="translate(595, 140)">
      <rect width="230" height="105" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REGIONAL HA SQL</text>
      <text x="12" y="42" class="node-title">Cloud SQL (PostgreSQL)</text>
      <text x="12" y="62" class="node-desc">Primary + standby failover zone</text>
      <text x="12" y="80" class="node-desc">Cross-region read replica</text>
      <text x="12" y="96" class="node-desc">Automated backups &amp; WAL archiving</text>
    </g>

    <g transform="translate(595, 260)">
      <rect width="230" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">VIDEO MEDIA STORAGE</text>
      <text x="12" y="42" class="node-title">Cloud Storage Bucket</text>
      <text x="12" y="62" class="node-desc">Dual-region (EUR) video storage</text>
      <text x="12" y="80" class="node-desc">Lifecycle policies (Nearline/Coldline)</text>
    </g>

    <!-- Transcoding Queue -->
    <rect x="870" y="85" width="230" height="380" class="tier-box" />
    <text x="885" y="112" class="tier-label">4. Video Transcoding</text>

    <g transform="translate(885, 140)">
      <rect width="200" height="90" class="node-card" />
      <text x="12" y="22" class="node-badge">VIDEO QUEUE</text>
      <text x="12" y="42" class="node-title">Cloud Pub/Sub</text>
      <text x="12" y="62" class="node-desc">Video upload notifications</text>
      <text x="12" y="78" class="node-desc">Asynchronous encoding queue</text>
    </g>

    <g transform="translate(885, 255)">
      <rect width="200" height="95" class="node-card" />
      <text x="12" y="22" class="node-badge">SERVERLESS WORKERS</text>
      <text x="12" y="42" class="node-title">Cloud Run Transcoder</text>
      <text x="12" y="62" class="node-desc">Scales to zero when idle</text>
      <text x="12" y="78" class="node-desc">Generates 720p/1080p HLS chunks</text>
    </g>

    <!-- Connectors -->
    <path d="M 140 200 L 140 215" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 140 290 L 140 305" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 347 L 295 200" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 235 347 L 295 335" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 200 L 595 192" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 335 L 595 307" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 825 307 L 885 185" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 985 230 L 985 255" class="edge-solid" marker-end="url(#arrow)" />
    """
    return _svg_template(
        "Online Learning Platform - Google Cloud Architecture",
        "Topology: Global CDN Edge Delivery, Dual-Region Compute, High-Availability SQL &amp; Asynchronous Media Transcoding",
        1130, 490, content
    )


def generate_tracking_svg() -> str:
    """gcp-parcel-tracking-checklist-medium.html"""
    content = """
    <!-- Ingestion Tier -->
    <rect x="30" y="85" width="230" height="380" class="tier-box" />
    <text x="45" y="112" class="tier-label">1. IoT Device Ingestion</text>

    <g transform="translate(45, 140)">
      <rect width="200" height="85" class="node-card" />
      <text x="12" y="24" class="node-title">Handheld Scanners</text>
      <text x="12" y="44" class="node-desc">Depot &amp; Van Barcode Scanners</text>
      <text x="12" y="62" class="node-desc">Cellular / WiFi Network</text>
    </g>

    <g transform="translate(45, 255)">
      <rect width="200" height="95" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">INGESTION TOPIC</text>
      <text x="12" y="44" class="node-title">Cloud Pub/Sub</text>
      <text x="12" y="64" class="node-desc">Topic: parcel-status-events</text>
      <text x="12" y="82" class="node-desc">High-throughput event ingestion</text>
    </g>

    <!-- Stream Processing -->
    <rect x="290" y="85" width="260" height="380" class="tier-box" />
    <text x="305" y="112" class="tier-label">2. Event Processor</text>

    <g transform="translate(305, 160)">
      <rect width="230" height="130" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">SERVERLESS PROCESSING</text>
      <text x="12" y="44" class="node-title">Cloud Run Event Worker</text>
      <text x="12" y="66" class="node-desc">• Consumes Pub/Sub push queue</text>
      <text x="12" y="84" class="node-desc">• Updates real-time parcel state</text>
      <text x="12" y="102" class="node-desc">• Writes analytics history stream</text>
      <text x="12" y="120" class="node-desc">• Autoscales with parcel load</text>
    </g>

    <!-- Storage Tier -->
    <rect x="580" y="85" width="250" height="380" class="tier-box" />
    <text x="595" y="112" class="tier-label">3. Dual Storage Tier</text>

    <g transform="translate(595, 140)">
      <rect width="220" height="100" class="node-card-active" />
      <text x="12" y="22" class="node-badge-green">REAL-TIME NO-SQL</text>
      <text x="12" y="44" class="node-title">Cloud Firestore</text>
      <text x="12" y="64" class="node-desc">Fast low-latency parcel state</text>
      <text x="12" y="82" class="node-desc">Indexed by tracking_number</text>
    </g>

    <g transform="translate(595, 265)">
      <rect width="220" height="95" class="node-card" />
      <text x="12" y="22" class="node-badge">ANALYTICS WAREHOUSE</text>
      <text x="12" y="44" class="node-title">BigQuery</text>
      <text x="12" y="64" class="node-desc">Long-term audit tracking events</text>
      <text x="12" y="82" class="node-desc">Partitioned by event timestamp</text>
    </g>

    <!-- Query API Tier -->
    <rect x="860" y="85" width="240" height="380" class="tier-box" />
    <text x="875" y="112" class="tier-label">4. Tracking Query API</text>

    <g transform="translate(875, 140)">
      <rect width="210" height="95" class="node-card" />
      <text x="12" y="22" class="node-badge">LOAD BALANCER</text>
      <text x="12" y="44" class="node-title">External ALB (europe-west3)</text>
      <text x="12" y="64" class="node-desc">Single-region endpoint</text>
      <text x="12" y="82" class="node-desc">Basic SSL policy</text>
    </g>

    <g transform="translate(875, 265)">
      <rect width="210" height="110" class="node-card-warn" />
      <text x="12" y="22" class="node-badge-warn">REGIONAL TRACKING SERVICE</text>
      <text x="12" y="44" class="node-title">Cloud Run Tracking API</text>
      <text x="12" y="64" class="node-desc">Public Tracking Endpoint</text>
      <text x="12" y="82" class="node-desc">Queries Firestore by ID</text>
      <text x="12" y="100" class="node-desc">Deployed across 3 zones</text>
    </g>

    <!-- Connectors -->
    <path d="M 145 225 L 145 255" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 245 302 L 305 225" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 225 L 595 190" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 535 225 L 595 312" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 875 320 L 815 190" class="edge-solid" marker-end="url(#arrow)" />
    <path d="M 980 235 L 980 265" class="edge-solid" marker-end="url(#arrow)" />
    """
    return _svg_template(
        "Global Parcel Tracking System - Google Cloud Architecture",
        "Topology: IoT Event Ingestion, Serverless Stream Processing, Real-Time Firestore &amp; Tracking API",
        1130, 490, content
    )


def main() -> None:
    diagrams = [
        ("retail-architecture", generate_retail_svg()),
        ("analytics-pipeline", generate_analytics_svg()),
        ("fraud-architecture", generate_fraud_svg()),
        ("aws-orders", generate_aws_svg()),
        ("payments-architecture", generate_payments_svg()),
        ("learning-architecture", generate_learning_svg()),
        ("tracking-architecture", generate_tracking_svg()),
    ]

    for name, svg_content in diagrams:
        svg_file = _SAMPLES_DIR / f"{name}.svg"
        png_file = _SAMPLES_DIR / f"{name}.png"

        # 1. Save SVG
        svg_file.write_text(svg_content.strip() + "\n", encoding="utf-8")
        print(f"[+] Generated {svg_file.name}")

        # 2. Render PNG using rsvg-convert
        try:
            subprocess.run(["rsvg-convert", "-o", str(png_file), str(svg_file)], check=True)
            print(f"[+] Rendered {png_file.name}")
        except Exception as e:
            print(f"[-] Could not convert {svg_file.name} to PNG: {e}")


if __name__ == "__main__":
    main()
