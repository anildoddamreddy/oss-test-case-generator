"""
OSS AI Test Generator - Hackathon Project
AI-powered Test Case & Cucumber Feature File Generator for OSS/Telecom domain
Stack: Python + Streamlit + Claude API
"""

import streamlit as st
import anthropic
import json, re, io, zipfile
from datetime import datetime

st.set_page_config(
    page_title="OSS AI Test Generator",
    page_icon="🧪",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
        padding: 2rem; border-radius: 12px; margin-bottom: 2rem;
        text-align: center; color: white;
    }
    .main-header h1 { font-size: 2.2rem; margin: 0; }
    .main-header p  { font-size: 1rem; color: #a8b2d8; margin-top: 0.5rem; }
    .test-case-card {
        background: #ffffff; border: 1px solid #e0e7ff;
        border-radius: 10px; padding: 1.2rem; margin: 0.8rem 0;
        box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }
    .badge {
        display: inline-block; padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600; margin-right: 4px;
    }
    .badge-functional { background:#d1fae5; color:#065f46; }
    .badge-negative   { background:#fee2e2; color:#991b1b; }
    .badge-boundary   { background:#fef3c7; color:#92400e; }
    .badge-p1         { background:#ede9fe; color:#5b21b6; }
    .badge-p2         { background:#dbeafe; color:#1e40af; }
    .feature-box {
        background: #0d1117; color: #c9d1d9; border-radius: 10px;
        padding: 1.5rem; font-family: 'Courier New', monospace;
        font-size: 0.85rem; line-height: 1.6;
        overflow-x: auto; white-space: pre;
    }
    .source-trace {
        background: #fffbeb; border: 1px solid #fcd34d;
        border-radius: 6px; padding: 0.6rem 1rem;
        font-size: 0.8rem; color: #78350f; margin-top: 0.4rem;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <h1>🧪 OSS AI Test Generator</h1>
    <p>AI-powered Test Case & Cucumber Feature File Generator — OSS/Telecom Domain</p>
    <small style="color:#6b7fa3;">Jira User Stories &nbsp;|&nbsp; OpenAPI &nbsp;|&nbsp; Postman → Cucumber Feature Files</small>
</div>
""", unsafe_allow_html=True)

if "generated_features" not in st.session_state:
    st.session_state.generated_features = {}

# ─────────────────────────────────────────────────────────────────
# DEMO MODE ENGINE
# Bypasses Jira + Claude API for live hackathon demo
# Replace DEMO_TEST_CASES below with real Claude output once you
# have an API key — or run with Claude API for live generation
# ─────────────────────────────────────────────────────────────────

DEMO_JIRA_STORY = {
  "issue_key": "OSS-4721",
  "title": "Alarm Notification Service - Real-time alarm forwarding to Northbound Interface",
  "description": "As an OSS Operator, I want the system to forward real-time alarm notifications to the NBI so upstream EMS/NMS systems can process active alarms from managed network elements.",
  "acceptance_criteria": """AC1: When a CRITICAL or MAJOR alarm is received from a managed NE (eNB/gNB/OLT), system SHALL forward to NBI within 5 seconds.
AC2: Alarm payload MUST include: alarmId, neId, neType, alarmCode, severity, alarmText, raisedTime (ISO 8601), managedObjectInstance.
AC3: When alarm is cleared at NE, system SHALL send CLEARED notification to NBI within 5 seconds referencing original alarmId.
AC4: If NBI unreachable, retry up to 3 times with exponential backoff (1s,2s,4s). After 3 failures, persist to dead-letter queue.
AC5: Suppress duplicate alarms - same alarmCode+neId within 60s window, only first forwarded. Duplicates discarded with suppression log.
AC6: Reject alarms with missing/invalid mandatory fields (alarmId, neId, severity). Rejected alarms must NOT be forwarded to NBI.
AC7: Pipeline SHALL handle minimum 500 alarm events/second under peak load without dropping alarms.""",
  "priority": "High", "issue_type": "Story",
  "story_points": 8, "labels": ["fault-management","northbound","OSS"],
  "components": ["Fault Management", "Northbound Interface"]
}

DEMO_TEST_CASES_JIRA = [
  {
    "tc_id": "TC_OSS_FM_001", "title": "Forward CRITICAL alarm to NBI within SLA",
    "type": "Functional", "priority": "P1",
    "tags": ["@smoke","@regression","@oss-fm","@p1"],
    "preconditions": ["OSS FM module is running","NBI endpoint is reachable","gNB NE-gNB-001 is registered in inventory"],
    "steps": [
      {"step":1,"action":"A CRITICAL alarm RRC_SETUP_FAILURE is raised on NE NE-gNB-001 (gNB)","expected":""},
      {"step":2,"action":"The FM module receives the alarm via SNMP trap","expected":""},
      {"step":3,"action":"Record the alarm receipt timestamp T1","expected":""},
      {"step":4,"action":"Monitor the NBI endpoint for incoming alarm notification","expected":"NBI receives alarm notification within 5 seconds of T1"}
    ],
    "test_data": {"neId":"NE-gNB-001","neType":"gNB","severity":"CRITICAL","alarmCode":"RRC_SETUP_FAILURE","sla_seconds":5},
    "outline": True,
    "outline_examples": {
      "headers": ["neId","neType","severity","alarmCode"],
      "rows": [
        {"neId":"NE-gNB-001","neType":"gNB","severity":"CRITICAL","alarmCode":"RRC_SETUP_FAILURE"},
        {"neId":"NE-eNB-042","neType":"eNB","severity":"MAJOR","alarmCode":"S1_LINK_FAILURE"},
        {"neId":"NE-OLT-007","neType":"OLT","severity":"CRITICAL","alarmCode":"PON_PORT_DOWN"}
      ]
    },
    "inferred": False, "source_ac": "Derived from AC1: 'system SHALL forward alarm to NBI within 5 seconds'"
  },
  {
    "tc_id": "TC_OSS_FM_002", "title": "Validate mandatory fields in alarm notification payload",
    "type": "Functional", "priority": "P1",
    "tags": ["@smoke","@regression","@oss-fm","@p1"],
    "preconditions": ["OSS FM module running","NBI endpoint reachable","Test NE registered"],
    "steps": [
      {"step":1,"action":"Trigger a MAJOR alarm on NE NE-gNB-001 with all mandatory fields populated","expected":""},
      {"step":2,"action":"Capture the alarm notification received at NBI endpoint","expected":""},
      {"step":3,"action":"Validate presence of fields: alarmId, neId, neType, alarmCode, severity, alarmText, raisedTime, managedObjectInstance","expected":"All 8 mandatory fields are present and non-null in the notification payload"},
      {"step":4,"action":"Validate raisedTime format is ISO 8601","expected":"raisedTime matches pattern yyyy-MM-ddTHH:mm:ssZ"}
    ],
    "test_data": {"required_fields":["alarmId","neId","neType","alarmCode","severity","alarmText","raisedTime","managedObjectInstance"]},
    "outline": False, "outline_examples": None,
    "inferred": False, "source_ac": "Derived from AC2: 'payload MUST include alarmId, neId, neType, alarmCode, severity...'"
  },
  {
    "tc_id": "TC_OSS_FM_003", "title": "Verify CLEARED notification references original alarmId",
    "type": "Functional", "priority": "P1",
    "tags": ["@regression","@oss-fm","@p1"],
    "preconditions": ["An active CRITICAL alarm ALM-20240301-00001 exists on NE-gNB-001","NBI endpoint is reachable"],
    "steps": [
      {"step":1,"action":"Clear alarm ALM-20240301-00001 at the NE level","expected":""},
      {"step":2,"action":"Monitor NBI endpoint for CLEARED notification","expected":""},
      {"step":3,"action":"Validate CLEARED notification arrives within 5 seconds","expected":"CLEARED notification received at NBI within 5 seconds"},
      {"step":4,"action":"Validate the cleared notification payload contains alarmId = ALM-20240301-00001 and severity = CLEARED","expected":"alarmId matches original and severity is CLEARED"}
    ],
    "test_data": {"originalAlarmId":"ALM-20240301-00001","expectedSeverity":"CLEARED","sla_seconds":5},
    "outline": False, "outline_examples": None,
    "inferred": False, "source_ac": "Derived from AC3: 'send CLEARED notification...must reference original alarmId'"
  },
  {
    "tc_id": "TC_OSS_FM_004", "title": "NBI retry with exponential backoff on unreachable endpoint",
    "type": "Negative", "priority": "P1",
    "tags": ["@regression","@oss-fm","@negative","@p1"],
    "preconditions": ["NBI endpoint is configured but unreachable (simulated network failure)","FM module is running"],
    "steps": [
      {"step":1,"action":"Trigger a CRITICAL alarm on NE-gNB-001","expected":""},
      {"step":2,"action":"Verify system attempts first delivery to NBI","expected":"First attempt made immediately"},
      {"step":3,"action":"Verify system retries after 1 second (retry 1)","expected":"Retry 1 at T+1s"},
      {"step":4,"action":"Verify system retries after 2 seconds (retry 2)","expected":"Retry 2 at T+3s"},
      {"step":5,"action":"Verify system retries after 4 seconds (retry 3)","expected":"Retry 3 at T+7s"},
      {"step":6,"action":"Verify alarm is placed in dead-letter queue after 3 failed retries","expected":"Alarm persisted to dead-letter queue. No further retry attempts made."}
    ],
    "test_data": {"retryAttempts":3,"backoffSeconds":[1,2,4],"dlqExpected":True},
    "outline": False, "outline_examples": None,
    "inferred": False, "source_ac": "Derived from AC4: 'retry up to 3 times with exponential backoff (1s, 2s, 4s)...dead-letter queue'"
  },
  {
    "tc_id": "TC_OSS_FM_005", "title": "Duplicate alarm suppression within 60-second window",
    "type": "Negative", "priority": "P2",
    "tags": ["@regression","@oss-fm","@negative","@p2"],
    "preconditions": ["FM module running with deduplication enabled","NBI endpoint reachable"],
    "steps": [
      {"step":1,"action":"Send alarm with alarmCode=RRC_SETUP_FAILURE from neId=NE-gNB-001 at time T","expected":"First alarm forwarded to NBI successfully"},
      {"step":2,"action":"Send identical alarm (same alarmCode + neId) at T+30s (within 60s window)","expected":"Duplicate suppressed — NOT forwarded to NBI. Suppression log entry created."},
      {"step":3,"action":"Send identical alarm at T+61s (outside 60s window)","expected":"Alarm forwarded to NBI (new dedup window started)"}
    ],
    "test_data": {"alarmCode":"RRC_SETUP_FAILURE","neId":"NE-gNB-001","dedupWindowSeconds":60},
    "outline": False, "outline_examples": None,
    "inferred": False, "source_ac": "Derived from AC5: 'suppress duplicate alarms...same alarmCode+neId within 60-second window'"
  },
  {
    "tc_id": "TC_OSS_FM_006", "title": "Reject alarm with missing mandatory fields",
    "type": "Negative", "priority": "P1",
    "tags": ["@smoke","@regression","@oss-fm","@negative","@p1"],
    "preconditions": ["FM module running"],
    "steps": [
      {"step":1,"action":"Submit alarm notification with missing alarmId field","expected":"Alarm rejected. Not forwarded to NBI. Error logged."},
      {"step":2,"action":"Submit alarm notification with null severity field","expected":"Alarm rejected. Not forwarded to NBI. Error logged."},
      {"step":3,"action":"Submit alarm notification with empty neId","expected":"Alarm rejected. Not forwarded to NBI. Error logged."}
    ],
    "test_data": {"missingFields":["alarmId","neId","severity"]},
    "outline": True,
    "outline_examples": {
      "headers": ["missingField","inputPayload","expectedOutcome"],
      "rows": [
        {"missingField":"alarmId","inputPayload":"{neId:'NE-gNB-001',severity:'CRITICAL',...}","expectedOutcome":"400 Rejected - alarmId missing"},
        {"missingField":"neId","inputPayload":"{alarmId:'ALM-001',severity:'CRITICAL',...}","expectedOutcome":"400 Rejected - neId missing"},
        {"missingField":"severity","inputPayload":"{alarmId:'ALM-001',neId:'NE-gNB-001',...}","expectedOutcome":"400 Rejected - severity missing"}
      ]
    },
    "inferred": False, "source_ac": "Derived from AC6: 'reject alarm notifications where mandatory fields (alarmId, neId, severity) are missing'"
  },
  {
    "tc_id": "TC_OSS_FM_007", "title": "Alarm forwarding boundary - severity level filter",
    "type": "Boundary", "priority": "P2",
    "tags": ["@regression","@oss-fm","@boundary","@p2"],
    "preconditions": ["FM module configured to forward CRITICAL and MAJOR only per AC1","NBI endpoint reachable"],
    "steps": [
      {"step":1,"action":"Send a WARNING severity alarm from NE-gNB-001","expected":"WARNING alarm is NOT forwarded to NBI (below threshold)"},
      {"step":2,"action":"Send a MAJOR severity alarm from NE-gNB-001","expected":"MAJOR alarm IS forwarded to NBI within 5 seconds"},
      {"step":3,"action":"Send a CRITICAL severity alarm from NE-gNB-001","expected":"CRITICAL alarm IS forwarded to NBI within 5 seconds"}
    ],
    "test_data": {"forwardedSeverities":["CRITICAL","MAJOR"],"suppressedSeverities":["WARNING","MINOR"]},
    "outline": True,
    "outline_examples": {
      "headers": ["severity","shouldForward","expectedSLA"],
      "rows": [
        {"severity":"CRITICAL","shouldForward":"YES","expectedSLA":"5 seconds"},
        {"severity":"MAJOR","shouldForward":"YES","expectedSLA":"5 seconds"},
        {"severity":"MINOR","shouldForward":"NO","expectedSLA":"N/A"},
        {"severity":"WARNING","shouldForward":"NO","expectedSLA":"N/A"}
      ]
    },
    "inferred": False, "source_ac": "Derived from AC1: 'CRITICAL or MAJOR alarm...SHALL forward' — boundary test on severity values"
  },
  {
    "tc_id": "TC_OSS_FM_008", "title": "Duplicate window boundary - exactly at 60-second mark",
    "type": "Boundary", "priority": "P2",
    "tags": ["@regression","@oss-fm","@boundary","@p2"],
    "preconditions": ["FM module running with deduplication enabled"],
    "steps": [
      {"step":1,"action":"Send alarm alarmCode=RRC_SETUP_FAILURE from NE-gNB-001 at T=0","expected":"Alarm forwarded to NBI"},
      {"step":2,"action":"Send identical alarm at exactly T=60s","expected":"Alarm at T=60s: behavior per implementation spec (boundary — verify if 60s is inclusive or exclusive)"},
      {"step":3,"action":"Send identical alarm at T=61s","expected":"Alarm forwarded (new dedup window)"}
    ],
    "test_data": {"dedupWindowSeconds":60,"testTimings":[0,59,60,61]},
    "outline": False, "outline_examples": None,
    "inferred": True,
    "source_ac": "Inferred from AC5 boundary: '60-second window' — exact boundary behavior (inclusive vs exclusive) not specified in AC"
  }
]

DEMO_TEST_CASES_API = {
  "POST /alarms": [
    {
      "tc_id": "TC_OSS_API_ALM_POST_001", "title": "Successfully ingest valid alarm from gNB network element",
      "type": "Functional", "priority": "P1",
      "tags": ["@smoke","@regression","@oss-fm","@api","@p1"],
      "preconditions": ["API server running","Valid JWT bearer token available","NE-gNB-001 registered in NE inventory"],
      "steps": [
        {"step":1,"action":"Send POST /alarms with valid AlarmInput payload for NE-gNB-001 with severity CRITICAL","expected":""},
        {"step":2,"action":"Validate HTTP response status","expected":"HTTP 201 Created"},
        {"step":3,"action":"Validate response body confirms alarm accepted","expected":"Response contains alarmId and status QUEUED_FOR_NBI_FORWARDING"}
      ],
      "test_data": {"alarmId":"ALM-20240301-00001","neId":"NE-gNB-001","neType":"gNB","alarmCode":"RRC_SETUP_FAILURE","severity":"CRITICAL","alarmText":"RRC Setup Failure exceeded threshold","raisedTime":"2024-03-01T10:00:00Z","managedObjectInstance":"ManagedElement=NE-gNB-001,GNBDUFunction=1"},
      "outline": True,
      "outline_examples": {
        "headers": ["neType","severity","expectedStatus"],
        "rows": [
          {"neType":"gNB","severity":"CRITICAL","expectedStatus":"201"},
          {"neType":"eNB","severity":"MAJOR","expectedStatus":"201"},
          {"neType":"OLT","severity":"MINOR","expectedStatus":"201"}
        ]
      },
      "inferred": False, "source_ac": "Derived from OpenAPI: POST /alarms 201 response — successful alarm ingestion"
    },
    {
      "tc_id": "TC_OSS_API_ALM_POST_002", "title": "Reject POST /alarms with missing mandatory alarmId field",
      "type": "Negative", "priority": "P1",
      "tags": ["@regression","@oss-fm","@api","@negative","@p1"],
      "preconditions": ["API server running","Valid JWT token available"],
      "steps": [
        {"step":1,"action":"Send POST /alarms with payload missing the alarmId field","expected":""},
        {"step":2,"action":"Validate HTTP response","expected":"HTTP 400 Bad Request"},
        {"step":3,"action":"Validate error response body","expected":"Error message references 'alarmId' as missing required field"}
      ],
      "test_data": {"missingField":"alarmId"},
      "outline": True,
      "outline_examples": {
        "headers": ["missingField","expectedStatus","expectedError"],
        "rows": [
          {"missingField":"alarmId","expectedStatus":"400","expectedError":"alarmId is required"},
          {"missingField":"neId","expectedStatus":"400","expectedError":"neId is required"},
          {"missingField":"severity","expectedStatus":"400","expectedError":"severity is required"},
          {"missingField":"raisedTime","expectedStatus":"400","expectedError":"raisedTime is required"}
        ]
      },
      "inferred": False, "source_ac": "Derived from OpenAPI: POST /alarms 400 response — validation failed on mandatory fields"
    },
    {
      "tc_id": "TC_OSS_API_ALM_POST_003", "title": "POST /alarms returns 409 for duplicate alarm within suppression window",
      "type": "Negative", "priority": "P2",
      "tags": ["@regression","@oss-fm","@api","@negative","@p2"],
      "preconditions": ["API server running","Alarm ALM-DUP-001 with alarmCode RRC_SETUP_FAILURE already ingested for NE-gNB-001 within last 60 seconds"],
      "steps": [
        {"step":1,"action":"Send POST /alarms with identical alarmCode=RRC_SETUP_FAILURE and neId=NE-gNB-001 within 60s of original","expected":""},
        {"step":2,"action":"Validate HTTP response","expected":"HTTP 409 Conflict"},
        {"step":3,"action":"Validate response body explains suppression reason","expected":"Response body indicates duplicate suppressed with original alarmId reference"}
      ],
      "test_data": {"alarmCode":"RRC_SETUP_FAILURE","neId":"NE-gNB-001","windowSeconds":60},
      "outline": False, "outline_examples": None,
      "inferred": False, "source_ac": "Derived from OpenAPI: POST /alarms 409 — duplicate alarm suppressed"
    },
    {
      "tc_id": "TC_OSS_API_ALM_POST_004", "title": "POST /alarms returns 401 with missing authorization token",
      "type": "Negative", "priority": "P1",
      "tags": ["@smoke","@regression","@oss-fm","@api","@security","@p1"],
      "preconditions": ["API server running"],
      "steps": [
        {"step":1,"action":"Send POST /alarms with valid payload but WITHOUT Authorization header","expected":""},
        {"step":2,"action":"Validate HTTP response","expected":"HTTP 401 Unauthorized"},
        {"step":3,"action":"Send POST /alarms with expired JWT token","expected":"HTTP 401 Unauthorized with message 'Token expired'"}
      ],
      "test_data": {"authScenarios":["no_token","expired_token","malformed_token"]},
      "outline": False, "outline_examples": None,
      "inferred": False, "source_ac": "Derived from OpenAPI: POST /alarms 401 — authentication failed"
    },
    {
      "tc_id": "TC_OSS_API_ALM_POST_005", "title": "POST /alarms boundary - invalid severity enum value",
      "type": "Boundary", "priority": "P2",
      "tags": ["@regression","@oss-fm","@api","@boundary","@p2"],
      "preconditions": ["API server running","Valid JWT token"],
      "steps": [
        {"step":1,"action":"Send POST /alarms with severity = 'HIGH' (not in enum CRITICAL/MAJOR/MINOR/WARNING/CLEARED)","expected":""},
        {"step":2,"action":"Validate HTTP response","expected":"HTTP 400 Bad Request with enum validation error"},
        {"step":3,"action":"Send POST /alarms with severity = '' (empty string)","expected":"HTTP 400 Bad Request"}
      ],
      "test_data": {"invalidSeverities":["HIGH","LOW","","null","UNKNOWN"],"validSeverities":["CRITICAL","MAJOR","MINOR","WARNING","CLEARED"]},
      "outline": True,
      "outline_examples": {
        "headers": ["severityValue","expectedStatus"],
        "rows": [
          {"severityValue":"CRITICAL","expectedStatus":"201"},
          {"severityValue":"HIGH","expectedStatus":"400"},
          {"severityValue":"","expectedStatus":"400"},
          {"severityValue":"critical","expectedStatus":"400"}
        ]
      },
      "inferred": False, "source_ac": "Derived from OpenAPI schema: severity enum [CRITICAL,MAJOR,MINOR,WARNING,CLEARED] — boundary on invalid values"
    }
  ]
}

with st.sidebar:
    st.markdown("## ⚙️ Configuration")

    st.markdown("### 🔑 API Keys")
    claude_api_key = st.text_input("Claude API Key", type="password", placeholder="sk-ant-...")

    st.markdown("---")
    st.markdown("### 🏢 Jira Settings")
    jira_base_url  = st.text_input("Jira Base URL", placeholder="https://yourorg.atlassian.net")
    jira_email     = st.text_input("Jira Email")
    jira_api_token = st.text_input("Jira API Token", type="password")

    st.markdown("---")
    st.markdown("### 🎛️ Generation Settings")
    oss_subdomain = st.multiselect(
        "OSS Sub-domain",
        ["Fault Management","Performance Management","Network Inventory",
         "Service Provisioning","Configuration Management","Network Topology"],
        default=["Fault Management"]
    )
    include_tags       = st.checkbox("Auto-generate Cucumber Tags", value=True)
    include_background = st.checkbox("Generate Background block", value=True)
    scenario_outline   = st.checkbox("Scenario Outlines for data-driven", value=True)

# ─── JIRA ───────────────────────────────────────────────────────────────────

def fetch_jira_story(issue_key, base_url, email, token):
    import requests
    from requests.auth import HTTPBasicAuth
    url  = f"{base_url.rstrip('/')}/rest/api/3/issue/{issue_key}"
    resp = requests.get(url, headers={"Accept":"application/json"},
                        auth=HTTPBasicAuth(email, token), timeout=15)
    if resp.status_code == 401: raise ValueError("Jira auth failed. Check email/token.")
    if resp.status_code == 404: raise ValueError(f"Issue '{issue_key}' not found.")
    resp.raise_for_status()
    return resp.json()


def _adf_to_text(node, depth=0):
    """Recursively convert Atlassian Document Format → plain text"""
    if not node: return ""
    t = node.get("type","")
    text = ""
    if t == "text":
        text = node.get("text","")
    elif t in ("paragraph","heading","doc"):
        for c in node.get("content",[]): text += _adf_to_text(c, depth)
        if t != "doc": text += "\n"
    elif t == "bulletList":
        for c in node.get("content",[]): text += "• " + _adf_to_text(c,depth+1).strip() + "\n"
    elif t == "orderedList":
        for i,c in enumerate(node.get("content",[]),1): text += f"{i}. " + _adf_to_text(c).strip() + "\n"
    elif t == "listItem":
        for c in node.get("content",[]): text += _adf_to_text(c,depth)
    else:
        for c in node.get("content",[]): text += _adf_to_text(c,depth)
    return text


def extract_jira_content(issue_data):
    fields = issue_data.get("fields",{})
    desc_raw = fields.get("description","")
    desc_text = _adf_to_text(desc_raw) if isinstance(desc_raw, dict) else (desc_raw or "")

    # Hunt for ACs in custom fields
    ac_text = ""
    for cf in ["customfield_10016","customfield_10028","customfield_10033","customfield_10034"]:
        val = fields.get(cf)
        if val and isinstance(val, str) and len(val) > 10:
            ac_text = val; break
        elif val and isinstance(val, dict):
            ac_text = _adf_to_text(val)
            if ac_text: break

    # Fallback: look for AC sections in description
    if not ac_text:
        match = re.search(
            r"(?:acceptance criteria|given|conditions)[\s:\n]+(.*?)(?:\n\n|\Z)",
            desc_text, re.IGNORECASE | re.DOTALL
        )
        if match: ac_text = match.group(1).strip()

    return {
        "issue_key":  issue_data.get("key",""),
        "title":      fields.get("summary","No title"),
        "description": desc_text,
        "acceptance_criteria": ac_text or desc_text,
        "priority":   fields.get("priority",{}).get("name","Medium"),
        "issue_type": fields.get("issuetype",{}).get("name","Story"),
        "story_points": fields.get("customfield_10016","N/A"),
        "labels":     fields.get("labels",[]),
        "components": [c.get("name","") for c in fields.get("components",[])],
    }


# ─── OPENAPI PARSER ─────────────────────────────────────────────────────────

def parse_openapi_spec(spec):
    endpoints = []
    info = spec.get("info",{})
    base_url = (spec.get("servers",[{}])[0]).get("url","")

    for path, path_item in spec.get("paths",{}).items():
        for method, operation in path_item.items():
            if method.lower() not in ["get","post","put","patch","delete","options"]:
                continue
            # Extract request schema
            req_schema = {}
            for mt in ["application/json","*/*"]:
                s = operation.get("requestBody",{}).get("content",{}).get(mt,{}).get("schema",{})
                if s: req_schema = s; break

            # Extract responses
            responses = {}
            for code, resp in operation.get("responses",{}).items():
                schema = {}
                for mt in ["application/json","*/*"]:
                    s = resp.get("content",{}).get(mt,{}).get("schema",{})
                    if s: schema = s; break
                responses[code] = {"description": resp.get("description",""), "schema": schema}

            endpoints.append({
                "api_title":    info.get("title","API"),
                "api_version":  info.get("version","1.0"),
                "base_url":     base_url,
                "path":         path,
                "method":       method.upper(),
                "operation_id": operation.get("operationId",f"{method}_{path}"),
                "summary":      operation.get("summary",""),
                "description":  operation.get("description",""),
                "tags":         operation.get("tags",[]),
                "parameters":   operation.get("parameters",[]) + path_item.get("parameters",[]),
                "request_schema": req_schema,
                "responses":    responses,
                "security":     operation.get("security", spec.get("security",[])),
            })
    return endpoints


# ─── POSTMAN PARSER ─────────────────────────────────────────────────────────

def parse_postman_collection(collection):
    endpoints = []
    info = collection.get("info",{})

    def walk(items, folder=""):
        for item in items:
            if "item" in item:
                walk(item["item"], folder_name=item.get("name",""))
            elif "request" in item:
                req = item["request"]
                url_obj = req.get("url",{})
                url_path = "/" + "/".join(url_obj.get("path",[])) if isinstance(url_obj,dict) else url_obj
                body_raw = req.get("body",{}).get("raw","") if req.get("body") else ""
                params = [{
                    "name": p.get("key"), "in": "query",
                    "description": p.get("description",""), "example": p.get("value","")
                } for p in (url_obj.get("query",[]) if isinstance(url_obj,dict) else [])]
                test_scripts = []
                for event in item.get("event",[]):
                    if event.get("listen") == "test":
                        test_scripts.append("\n".join(event.get("script",{}).get("exec",[])))
                endpoints.append({
                    "api_title":   info.get("name","Postman Collection"),
                    "collection_folder": folder,
                    "path":        url_path,
                    "method":      req.get("method","GET").upper(),
                    "operation_id": item.get("name",""),
                    "summary":     item.get("name",""),
                    "description": req.get("description",""),
                    "parameters":  params,
                    "body_raw":    body_raw,
                    "responses":   {},
                    "test_scripts": test_scripts,
                })
    walk(collection.get("item",[]))
    return endpoints

OSS_SYSTEM_PROMPT = """You are a Senior QA Automation Engineer with 14 years of experience in OSS/Telecom.

TELECOM OSS EXPERTISE:
- Fault Management (FM): Alarm lifecycle, correlation, suppression, CEI
- Performance Management (PM): KPI/KQI collection, threshold breaches, PMRP jobs
- Network Inventory: NE lifecycle, topology discovery, reconciliation
- Service Provisioning: Order fulfillment, service activation, rollback
- Configuration Management: NETCONF/YANG, CM backup/restore
- TM Forum APIs: TMF 641, TMF 628, TMF 642
- Network Elements: eNB, gNB, OLT, ONU, VNF, CNF, ROADM

ANTI-HALLUCINATION RULES (CRITICAL):
1. ONLY generate test cases based on what is EXPLICITLY in the input
2. DO NOT invent field names, endpoints, or rules not in the input
3. Mark inferred test cases with "inferred": true
4. Use placeholders like <network_element_id>, <alarm_id>, <ne_type> for unknowns
5. Every test case MUST have "source_ac" referencing its input origin

OUTPUT: Return ONLY a valid JSON array. No markdown, no explanation, no backticks.

JSON Schema:
[{
  "tc_id": "TC_OSS_FM_001",
  "title": "Short descriptive title",
  "type": "Functional|Negative|Boundary",
  "priority": "P1|P2|P3",
  "tags": ["@smoke","@regression","@oss-fm"],
  "preconditions": ["Condition 1"],
  "steps": [{"step":1,"action":"Do X","expected":"Y happens"}],
  "test_data": {"key":"value"},
  "outline": false,
  "outline_examples": {"headers":["col1"],"rows":[{"col1":"val1"}]},
  "inferred": false,
  "source_ac": "Derived from: '<exact text snippet>'"
}]"""


def build_jira_prompt(story, oss_subdomain, scenario_outline):
    return f"""
JIRA STORY:
Issue:     {story['issue_key']}
Title:     {story['title']}
Priority:  {story['priority']}
Components:{', '.join(story['components']) or 'N/A'}

DESCRIPTION + ACCEPTANCE CRITERIA (free-text):
{story['acceptance_criteria'][:3000]}

OSS CONTEXT: {', '.join(oss_subdomain)}

Generate test cases covering: Functional (happy path), Negative (error/invalid), Boundary (edge cases).
{"Mark data-driven cases with outline=true and provide outline_examples with 3+ rows." if scenario_outline else ""}
Use telecom placeholder values. Minimum 3, maximum 15 test cases.
Return ONLY the JSON array.
"""


def build_api_prompt(endpoint, oss_subdomain, scenario_outline, source):
    return f"""
API SPEC ({source}):
Title:       {endpoint.get('api_title','')}
Operation:   {endpoint['method']} {endpoint['path']}
Summary:     {endpoint.get('summary','')}
Description: {endpoint.get('description','')}

PARAMETERS:
{json.dumps(endpoint.get('parameters',[]), indent=2)[:1500]}

REQUEST SCHEMA:
{json.dumps(endpoint.get('request_schema',{}), indent=2)[:1000]}

RESPONSE CODES:
{json.dumps({k: v.get('description','') for k,v in endpoint.get('responses',{}).items()}, indent=2)}

OSS CONTEXT: {', '.join(oss_subdomain)}

Generate test cases for ALL response codes. Test valid/invalid params, missing required fields,
auth failures. {"Use Scenario Outlines for data-driven cases with 3+ example rows." if scenario_outline else ""}
Return ONLY the JSON array.
"""


def call_claude(system_prompt, user_prompt, api_key):
    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role":"user","content":user_prompt}]
    )
    return msg.content[0].text


def safe_parse_json(raw):
    raw = re.sub(r"```(?:json)?","",raw).strip().rstrip("`").strip()
    start, end = raw.find("["), raw.rfind("]") + 1
    if start == -1 or end == 0:
        raise ValueError("No JSON array in Claude response")
    return json.loads(raw[start:end])

def generate_feature_file(test_cases, feature_title, source_ref, oss_subdomain,
                           include_tags, include_background):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# Generated by OSS AI Test Generator",
        f"# Source: {source_ref}",
        f"# OSS Domain: {', '.join(oss_subdomain)}",
        f"# Generated: {now}",
        f"# Total Scenarios: {len(test_cases)}",
        "",
    ]
    if include_tags:
        domain_tags = {tag for tc in test_cases for tag in tc.get("tags",[])
                       if tag.startswith(("@oss","@telecom"))}
        if domain_tags: lines.append(" ".join(sorted(domain_tags)))

    lines += [
        f"Feature: {feature_title}",
        f"  As an OSS engineer",
        f"  I want to verify {feature_title.lower()}",
        f"  So that the OSS system operates correctly",
        "",
    ]
    if include_background:
        lines += [
            "  Background:",
            "    Given the OSS system is up and accessible",
            "    And the user is authenticated with valid credentials",
            "    And the test network elements are available",
            "",
        ]

    for tc in test_cases:
        is_outline = tc.get("outline", False) and tc.get("outline_examples")

        if include_tags:
            all_tags = list(set(
                tc.get("tags",[]) +
                [f"@{tc.get('type','functional').lower()}",
                 f"@{tc.get('priority','p2').lower()}"]
            ))
            lines.append("  " + " ".join(sorted(all_tags)))

        kw = "Scenario Outline" if is_outline else "Scenario"
        lines.append(f"  {kw}: [{tc.get('tc_id','')}] {tc.get('title','')}")

        if tc.get("preconditions"):
            lines.append(f"    # Preconditions: {'; '.join(tc['preconditions'])}")

        steps = tc.get("steps",[])
        for i, step in enumerate(steps):
            action   = step.get("action","")
            expected = step.get("expected","")

            if i == 0:      gherkin_kw = "Given"
            elif i == 1:    gherkin_kw = "When"
            elif i == len(steps)-1: gherkin_kw = "Then"
            else:           gherkin_kw = "And"

            lines.append(f"    {gherkin_kw} {action}")
            if expected and i == len(steps)-1:
                lines.append(f"    Then {expected}")

        if tc.get("test_data"):
            lines.append(f"    # Test Data: {json.dumps(tc['test_data'])}")
        if tc.get("source_ac"):
            lines.append(f"    # Traceability: {tc['source_ac']}")
        if tc.get("inferred"):
            lines.append("    # ⚠️  REVIEW: Inferred from vague requirements — verify before use")

        if is_outline:
            ex = tc["outline_examples"]
            if "headers" in ex and "rows" in ex:
                headers = ex["headers"]
                rows    = ex["rows"]
                col_w   = [max(len(h), max(len(str(r.get(h,""))) for r in rows)) for h in headers]
                lines.append("")
                lines.append("    Examples:")
                lines.append("      | " + " | ".join(h.ljust(w) for h,w in zip(headers,col_w)) + " |")
                for row in rows:
                    lines.append("      | " + " | ".join(str(row.get(h,"")).ljust(w) for h,w in zip(headers,col_w)) + " |")
        lines.append("")

    return "\n".join(lines)

def display_test_cases(test_cases):
    type_cls  = {"Functional":"badge-functional","Negative":"badge-negative","Boundary":"badge-boundary"}
    prio_cls  = {"P1":"badge-p1","P2":"badge-p2","P3":"badge-p2"}

    for tc in test_cases:
        t  = tc.get("type","Functional")
        p  = tc.get("priority","P2")
        inf_html = '<span class="badge" style="background:#fee2e2;color:#991b1b;">⚠️ Inferred</span>' \
                   if tc.get("inferred") else ""
        st.markdown(f"""
        <div class="test-case-card">
            <strong>{tc.get("tc_id","")}</strong> — {tc.get("title","")}
            <br/>
            <span class="badge {type_cls.get(t,'badge-functional')}">{t}</span>
            <span class="badge {prio_cls.get(p,'badge-p2')}">{p}</span>
            {inf_html}
        </div>""", unsafe_allow_html=True)

        with st.expander(f"📋 {tc.get('tc_id','')} — Details"):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Steps:**")
                for s in tc.get("steps",[]):
                    st.markdown(f"**{s['step']}.** {s['action']}")
                    st.caption(f"✅ {s['expected']}")
            with c2:
                st.markdown("**Tags:**")
                st.code(" ".join(tc.get("tags",[])))
                if tc.get("test_data"):
                    st.markdown("**Test Data:**")
                    st.json(tc["test_data"])
            if tc.get("source_ac"):
                st.markdown(f'<div class="source-trace">📌 {tc["source_ac"]}</div>',
                            unsafe_allow_html=True)
            if tc.get("outline_examples") and "rows" in tc["outline_examples"]:
                import pandas as pd
                ex = tc["outline_examples"]
                st.dataframe(pd.DataFrame(ex["rows"])[ex["headers"]])


tab1, tab2, tab3, tab4 = st.tabs([
    "📋 Jira Story → Feature File",
    "🔌 API Spec → Feature File",
    "📦 Download Center",
    "🎯 Demo & Validation"
])

# ── TAB 1: JIRA ──────────────────────────────────────────────────────────────
with tab1:
    st.markdown("### Step 1 — Fetch Jira Story")
    col1, col2 = st.columns([2,1])
    with col1:
        issue_key = st.text_input("Jira Issue Key", placeholder="OSS-1234")
    with col2:
        st.markdown("<br/>",unsafe_allow_html=True)
        if st.button("🔍 Fetch Story", type="primary", use_container_width=True):
            if not all([claude_api_key, jira_base_url, jira_email, jira_api_token, issue_key]):
                st.error("Fill in all sidebar fields + issue key.")
            else:
                with st.spinner(f"Fetching {issue_key}..."):
                    try:
                        raw   = fetch_jira_story(issue_key, jira_base_url, jira_email, jira_api_token)
                        story = extract_jira_content(raw)
                        st.session_state["jira_story"] = story
                        st.success(f"✅ {story['title']}")
                    except Exception as e:
                        st.error(f"❌ {e}")

    if "jira_story" in st.session_state:
        story = st.session_state["jira_story"]
        with st.expander("📄 Story Content", expanded=True):
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("Issue", story["issue_key"])
            c2.metric("Priority", story["priority"])
            c3.metric("Type", story["issue_type"])
            c4.metric("Story Points", story["story_points"])
            st.info(story["title"])
            st.text_area("Acceptance Criteria", story["acceptance_criteria"][:2000],
                         height=200, label_visibility="visible")

        st.markdown("### Step 2 — Generate Test Cases")
        if st.button("🤖 Generate with Claude", type="primary", key="jira_gen"):
            with st.spinner("Analyzing story..."):
                try:
                    raw_resp   = call_claude(OSS_SYSTEM_PROMPT,
                                            build_jira_prompt(story, oss_subdomain, scenario_outline),
                                            claude_api_key)
                    test_cases = safe_parse_json(raw_resp)
                    st.session_state["jira_test_cases"] = test_cases
                    st.success(f"✅ {len(test_cases)} test cases generated")
                except Exception as e:
                    st.error(f"❌ {e}")

    if "jira_test_cases" in st.session_state:
        tcs = st.session_state["jira_test_cases"]
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Total",len(tcs))
        c2.metric("Functional", sum(1 for t in tcs if t.get("type")=="Functional"))
        c3.metric("Negative",   sum(1 for t in tcs if t.get("type")=="Negative"))
        c4.metric("Boundary",   sum(1 for t in tcs if t.get("type")=="Boundary"))

        st.markdown("### Step 3 — Review Test Cases")
        display_test_cases(tcs)

        st.markdown("### Step 4 — Generate Feature File")
        feat_title = st.text_input("Feature Title",
                                   value=st.session_state.get("jira_story",{}).get("title","OSS Feature"))
        if st.button("⚙️ Generate .feature File", type="primary"):
            ref     = st.session_state["jira_story"]["issue_key"]
            content = generate_feature_file(tcs, feat_title, ref, oss_subdomain,
                                            include_tags, include_background)
            fname = f"{ref.replace('-','_')}.feature"
            st.session_state["jira_feature"] = content
            st.session_state.generated_features[fname] = content

        if "jira_feature" in st.session_state:
            st.markdown(f'<div class="feature-box">{st.session_state["jira_feature"]}</div>',
                        unsafe_allow_html=True)
            ref = st.session_state["jira_story"]["issue_key"]
            st.download_button("⬇️ Download .feature",
                               st.session_state["jira_feature"],
                               file_name=f"{ref.replace('-','_')}.feature",
                               use_container_width=True)


# ── TAB 2: API SPEC ──────────────────────────────────────────────────────────
with tab2:
    st.markdown("### Step 1 — Upload API Spec")
    spec_type = st.radio("Format", ["OpenAPI / Swagger JSON","Postman Collection v2.1"], horizontal=True)
    uploaded  = st.file_uploader("Upload JSON", type=["json"])

    if uploaded:
        try:
            spec = json.load(uploaded)
            endpoints = parse_openapi_spec(spec) if "OpenAPI" in spec_type else parse_postman_collection(spec)
            st.session_state["api_endpoints"]   = endpoints
            st.session_state["api_source_type"] = "OpenAPI" if "OpenAPI" in spec_type else "Postman"
            st.success(f"✅ {len(endpoints)} endpoints found")
        except Exception as e:
            st.error(f"❌ {e}")

    if "api_endpoints" in st.session_state:
        endpoints   = st.session_state["api_endpoints"]
        source_type = st.session_state["api_source_type"]
        ep_labels   = [f"{ep['method']:6} {ep['path']} — {ep.get('summary','')}" for ep in endpoints]

        selected = st.multiselect("Select endpoints (empty = ALL)",
                                  range(len(ep_labels)), format_func=lambda i: ep_labels[i])
        to_process = [endpoints[i] for i in selected] if selected else endpoints
        st.caption(f"Processing: **{len(to_process)}** endpoints")

        if st.button(f"🤖 Generate for {len(to_process)} endpoint(s)", type="primary"):
            if not claude_api_key:
                st.error("Enter Claude API Key in sidebar.")
            else:
                results  = {}
                prog     = st.progress(0)
                status   = st.empty()
                for i, ep in enumerate(to_process):
                    label = f"{ep['method']} {ep['path']}"
                    status.text(f"Processing {i+1}/{len(to_process)}: {label}")
                    try:
                        raw_resp   = call_claude(OSS_SYSTEM_PROMPT,
                                                 build_api_prompt(ep,oss_subdomain,scenario_outline,source_type),
                                                 claude_api_key)
                        tcs        = safe_parse_json(raw_resp)
                        feat_title = f"{ep.get('api_title','')} — {label}"
                        content    = generate_feature_file(tcs, feat_title, f"{source_type}: {label}",
                                                           oss_subdomain, include_tags, include_background)
                        safe_name  = re.sub(r'[^a-zA-Z0-9_]','_',label).strip("_")
                        fname      = f"{safe_name}.feature"
                        results[fname]  = {"endpoint":label,"test_cases":tcs,"feature_file":content,"filename":fname}
                        st.session_state.generated_features[fname] = content
                    except Exception as e:
                        st.warning(f"⚠️ {label}: {e}")
                    prog.progress((i+1)/len(to_process))

                st.session_state["api_results"] = results
                status.success(f"✅ Done! {len(results)} feature files generated.")
                prog.empty()

    if "api_results" in st.session_state:
        results = st.session_state["api_results"]
        c1,c2 = st.columns(2)
        c1.metric("Feature Files", len(results))
        c2.metric("Total TCs", sum(len(r["test_cases"]) for r in results.values()))

        for fname, r in results.items():
            with st.expander(f"📄 {r['endpoint']} — {len(r['test_cases'])} TCs"):
                display_test_cases(r["test_cases"])
                st.markdown(f'<div class="feature-box">{r["feature_file"][:2000]}</div>',
                            unsafe_allow_html=True)
                st.download_button(f"⬇️ {fname}", r["feature_file"],
                                   file_name=fname, key=f"dl_{fname}")


# ── TAB 3: DOWNLOAD CENTER ────────────────────────────────────────────────────
with tab3:
    st.markdown("### 📦 Download All Feature Files")
    if st.session_state.generated_features:
        feats = st.session_state.generated_features
        c1,c2,c3 = st.columns(3)
        c1.metric("Files Ready", len(feats))
        c2.metric("Scenarios",
                  sum(f.count("Scenario:") + f.count("Scenario Outline:") for f in feats.values()))
        c3.metric("Lines", sum(len(f.splitlines()) for f in feats.values()))

        for fn in feats: st.markdown(f"✅ `{fn}`")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for fn, content in feats.items():
                zf.writestr(f"features/{fn}", content)
            zf.writestr("README.md", f"""# OSS AI Test Generator — Feature Files
Generated: {datetime.now().strftime("%Y-%m-%d %H:%M")}
Files: {len(feats)}

## Usage with Cucumber + Java
1. Copy features/ folder to src/test/resources/
2. mvn test -Dcucumber.features=src/test/resources/features/
3. Tag filter: mvn test -Dcucumber.filter.tags="@smoke"

## Notes
- Replace <placeholder> values with real test data
- Review scenarios marked ⚠️ REVIEW (inferred from vague requirements)
- Step definitions must be implemented in Java
""")
        buf.seek(0)
        st.download_button("⬇️ Download All as ZIP",
                           buf.getvalue(),
                           file_name=f"oss_features_{datetime.now().strftime('%Y%m%d_%H%M')}.zip",
                           mime="application/zip", type="primary", use_container_width=True)

        if st.button("🗑️ Clear All"):
            for key in ["generated_features","jira_story","jira_test_cases",
                        "jira_feature","api_endpoints","api_results"]:
                st.session_state.pop(key, None)
            st.session_state.generated_features = {}
            st.rerun()
    else:
        st.info("No files yet. Generate from Tab 1 (Jira) or Tab 2 (API Spec).")

# ─────────────────────────────────────────────────────────────────
# VALIDATION ENGINE - Add to app.py Tab 4
# ─────────────────────────────────────────────────────────────────

def validate_feature_file(feature_content: str, test_cases: list, source_type: str) -> dict:
    """
    Comprehensive validator for generated .feature files.
    Returns structured report with pass/fail/warning per check.
    """
    lines   = feature_content.splitlines()
    results = {
        "checks": [],
        "total": 0, "passed": 0, "warnings": 0, "failed": 0,
        "score": 0
    }

    def add_check(category, name, status, message, detail=""):
        results["checks"].append({
            "category": category, "name": name, "status": status,
            "message": message, "detail": detail
        })
        results["total"] += 1
        if status == "PASS":    results["passed"]   += 1
        elif status == "WARN":  results["warnings"] += 1
        elif status == "FAIL":  results["failed"]   += 1

    # ── 1. GHERKIN SYNTAX ────────────────────────────────────────
    has_feature   = any(l.strip().startswith("Feature:") for l in lines)
    has_scenario  = any(l.strip().startswith(("Scenario:","Scenario Outline:")) for l in lines)
    has_given     = any(l.strip().startswith(("Given ","And ","But ")) for l in lines)
    has_when      = any(l.strip().startswith(("When ","And ")) for l in lines)
    has_then      = any(l.strip().startswith(("Then ","And ")) for l in lines)

    add_check("Gherkin Syntax", "Feature block present",
              "PASS" if has_feature else "FAIL",
              "Feature: keyword found" if has_feature else "Missing Feature: declaration")

    add_check("Gherkin Syntax", "Scenario blocks present",
              "PASS" if has_scenario else "FAIL",
              "One or more Scenario/Scenario Outline blocks found" if has_scenario else "No Scenario blocks found")

    add_check("Gherkin Syntax", "Given-When-Then structure",
              "PASS" if (has_given and has_then) else "WARN",
              "GWT keywords present" if (has_given and has_then) else "Missing When or Then steps in some scenarios")

    # Orphan steps (no parent scenario)
    scenario_lines = [i for i,l in enumerate(lines) if l.strip().startswith(("Scenario:","Scenario Outline:"))]
    add_check("Gherkin Syntax", "Scenario count matches test cases",
              "PASS" if len(scenario_lines) == len(test_cases) else "WARN",
              f"Found {len(scenario_lines)} scenarios for {len(test_cases)} test cases",
              f"Some Scenario Outlines count as 1 scenario but cover multiple rows")

    # Check Examples table for each Scenario Outline
    outline_sections = []
    for i, line in enumerate(lines):
        if "Scenario Outline:" in line:
            # Look for Examples: within next 30 lines
            has_examples = any("Examples:" in lines[j] for j in range(i, min(i+30, len(lines))))
            outline_sections.append((i, line.strip(), has_examples))

    if outline_sections:
        all_have_examples = all(h for _,_,h in outline_sections)
        add_check("Scenario Outline", "All Outlines have Examples tables",
                  "PASS" if all_have_examples else "FAIL",
                  f"{sum(1 for _,_,h in outline_sections if h)}/{len(outline_sections)} Scenario Outlines have Examples tables",
                  "\n".join(f"  Line {i}: {t}" for i,t,h in outline_sections if not h))

        # Validate Examples table structure (header + at least 2 rows)
        for ei, line_content in enumerate(lines):
            if "Examples:" in line_content:
                table_lines = []
                for j in range(ei+1, min(ei+20, len(lines))):
                    if lines[j].strip().startswith("|"):
                        table_lines.append(lines[j])
                    elif lines[j].strip() and not lines[j].strip().startswith("|"):
                        break
                add_check("Scenario Outline", f"Examples table has header+data rows",
                          "PASS" if len(table_lines) >= 2 else "FAIL",
                          f"Found {len(table_lines)} rows (need header + ≥1 data row)",
                          f"Near: {line_content.strip()}")

    # ── 2. TRACEABILITY ──────────────────────────────────────────
    trace_lines = [l for l in lines if "# Traceability:" in l]
    inferred_lines = [l for l in lines if "⚠️  REVIEW" in l]
    trace_coverage = len(trace_lines) / max(len(test_cases), 1)

    add_check("Traceability", "AC-to-TC traceability comments",
              "PASS" if trace_coverage >= 0.8 else "WARN" if trace_coverage >= 0.5 else "FAIL",
              f"{len(trace_lines)}/{len(test_cases)} test cases have traceability comments ({trace_coverage:.0%})",
              f"Traceability coverage: {trace_coverage:.0%}")

    inferred_ratio = len(inferred_lines) / max(len(test_cases), 1)
    add_check("Traceability", "Inferred TC ratio",
              "PASS" if inferred_ratio <= 0.2 else "WARN" if inferred_ratio <= 0.4 else "FAIL",
              f"{len(inferred_lines)}/{len(test_cases)} TCs are inferred ({inferred_ratio:.0%})",
              f"{'✅ Low hallucination risk' if inferred_ratio <= 0.2 else '⚠️ Review inferred scenarios carefully'}")

    # ── 3. TAG COMPLETENESS ──────────────────────────────────────
    tag_lines = [l.strip() for l in lines if l.strip().startswith("@")]
    has_smoke      = any("@smoke"      in t for t in tag_lines)
    has_regression = any("@regression" in t for t in tag_lines)
    has_priority   = any(any(p in t for p in ["@p1","@p2","@p3"]) for t in tag_lines)
    has_domain     = any("@oss" in t for t in tag_lines)

    add_check("Tag Completeness", "@smoke tag present",
              "PASS" if has_smoke else "WARN",
              "@smoke tag found for critical path scenarios" if has_smoke else "No @smoke tags — add to P1 critical path scenarios")

    add_check("Tag Completeness", "@regression tag present",
              "PASS" if has_regression else "WARN",
              "@regression tag found" if has_regression else "No @regression tags present")

    add_check("Tag Completeness", "Priority tags (@p1/@p2/@p3)",
              "PASS" if has_priority else "FAIL",
              "Priority tags present" if has_priority else "Missing priority tags — required for test execution filtering")

    add_check("Tag Completeness", "OSS domain tags (@oss-*)",
              "PASS" if has_domain else "WARN",
              "OSS domain tags present" if has_domain else "No @oss-* domain tags — add for domain-based filtering")

    # ── 4. TEST CASE TYPE COVERAGE ───────────────────────────────
    tc_types = [tc.get("type","") for tc in test_cases]
    has_functional = "Functional" in tc_types
    has_negative   = "Negative"   in tc_types
    has_boundary   = "Boundary"   in tc_types

    type_counts = {t: tc_types.count(t) for t in set(tc_types)}
    add_check("Coverage", "Functional (happy path) scenarios",
              "PASS" if has_functional else "FAIL",
              f"{type_counts.get('Functional',0)} Functional scenario(s)")

    add_check("Coverage", "Negative / error scenarios",
              "PASS" if has_negative else "WARN",
              f"{type_counts.get('Negative',0)} Negative scenario(s)")

    add_check("Coverage", "Boundary / edge case scenarios",
              "PASS" if has_boundary else "WARN",
              f"{type_counts.get('Boundary',0)} Boundary scenario(s)")

    # ── 5. BACKGROUND BLOCK ──────────────────────────────────────
    has_background = any("Background:" in l for l in lines)
    add_check("Structure", "Background block for shared preconditions",
              "PASS" if has_background else "WARN",
              "Background block present" if has_background else "No Background block — consider adding shared preconditions")

    # ── 6. TC ID UNIQUENESS ──────────────────────────────────────
    tc_ids = [tc.get("tc_id","") for tc in test_cases]
    unique_ids = len(set(tc_ids))
    add_check("Structure", "Unique TC IDs",
              "PASS" if unique_ids == len(tc_ids) else "FAIL",
              f"All {unique_ids} TC IDs are unique" if unique_ids == len(tc_ids) else f"{len(tc_ids)-unique_ids} duplicate TC IDs found")

    # ── SCORE ────────────────────────────────────────────────────
    results["score"] = round((results["passed"] / results["total"]) * 100) if results["total"] > 0 else 0
    return results


def render_validation_report(val_result: dict, title: str):
    """Render styled validation report in Streamlit"""
    score   = val_result["score"]
    total   = val_result["total"]
    passed  = val_result["passed"]
    warnings= val_result["warnings"]
    failed  = val_result["failed"]

    color = "#16a34a" if score >= 80 else "#d97706" if score >= 60 else "#dc2626"
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"

    st.markdown(f"""
    <div style="background:linear-gradient(135deg,#1a1a2e,#0f3460);
                border-radius:12px;padding:1.5rem;color:white;margin-bottom:1.5rem;">
        <h3 style="margin:0;color:white;">📊 Validation Report — {title}</h3>
        <div style="display:flex;gap:2rem;margin-top:1rem;flex-wrap:wrap;">
            <div style="text-align:center;">
                <div style="font-size:3rem;font-weight:bold;color:{color};">{score}%</div>
                <div style="font-size:1rem;color:#a8b2d8;">Quality Score</div>
            </div>
            <div style="text-align:center;">
                <div style="font-size:3rem;font-weight:bold;color:{color};">{grade}</div>
                <div style="font-size:1rem;color:#a8b2d8;">Grade</div>
            </div>
            <div style="margin-left:auto;display:flex;gap:1.5rem;align-items:center;">
                <div style="text-align:center;">
                    <div style="font-size:1.8rem;font-weight:bold;color:#4ade80;">✅ {passed}</div>
                    <div style="font-size:0.8rem;color:#a8b2d8;">PASSED</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:1.8rem;font-weight:bold;color:#fbbf24;">⚠️ {warnings}</div>
                    <div style="font-size:0.8rem;color:#a8b2d8;">WARNINGS</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:1.8rem;font-weight:bold;color:#f87171;">❌ {failed}</div>
                    <div style="font-size:0.8rem;color:#a8b2d8;">FAILED</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:1.8rem;font-weight:bold;color:#93c5fd;">{total}</div>
                    <div style="font-size:0.8rem;color:#a8b2d8;">TOTAL</div>
                </div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Group checks by category
    categories = {}
    for check in val_result["checks"]:
        cat = check["category"]
        categories.setdefault(cat, []).append(check)

    for category, checks in categories.items():
        cat_passed = sum(1 for c in checks if c["status"]=="PASS")
        cat_total  = len(checks)
        with st.expander(f"**{category}** — {cat_passed}/{cat_total} checks passed", expanded=True):
            for check in checks:
                icon  = "✅" if check["status"]=="PASS" else "⚠️" if check["status"]=="WARN" else "❌"
                color = "#16a34a" if check["status"]=="PASS" else "#d97706" if check["status"]=="WARN" else "#dc2626"
                st.markdown(f"""
                <div style="border-left:3px solid {color};padding:0.5rem 1rem;
                            margin:0.3rem 0;background:#f9fafb;border-radius:0 6px 6px 0;">
                    {icon} <strong>{check['name']}</strong><br/>
                    <span style="color:#374151;font-size:0.875rem;">{check['message']}</span>
                    {f'<br/><span style="color:#6b7280;font-size:0.8rem;">{check["detail"]}</span>' if check.get("detail") else ""}
                </div>
                """, unsafe_allow_html=True)

# ── TAB 4: DEMO MODE + VALIDATION ────────────────────────────────
with tab4:   # Add tab4 to: tab1,tab2,tab3,tab4 = st.tabs([...,"🎯 Demo & Validation"])
    st.markdown("### 🎯 Demo Mode — Pre-loaded OSS Fault Management Data")
    st.info("ℹ️ This tab runs the full pipeline with **pre-loaded sample data** — no Jira or Claude API key needed. Perfect for live hackathon demo!")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 📋 Sample Jira Story")
        st.markdown(f"**Issue:** `{DEMO_JIRA_STORY['issue_key']}` | **Priority:** {DEMO_JIRA_STORY['priority']}")
        st.info(DEMO_JIRA_STORY['title'])
        with st.expander("View Acceptance Criteria (7 ACs)"):
            for line in DEMO_JIRA_STORY['acceptance_criteria'].splitlines():
                if line.strip(): st.markdown(f"- {line.strip()}")

    with col2:
        st.markdown("#### 🔌 Sample OpenAPI Spec")
        st.markdown("**API:** OSS Fault Management - Alarm API v2.1")
        st.markdown("**Endpoints:** POST /alarms, GET /alarms, GET /alarms/{id}, PATCH /alarms/{id}, POST /alarms/subscriptions")
        st.markdown("**Standard:** TMF 642 compliant")
        st.markdown("**Auth:** JWT Bearer")

    st.markdown("---")

    demo_col1, demo_col2 = st.columns(2)
    run_jira_demo = demo_col1.button("▶️ Run Jira Story Demo", type="primary", use_container_width=True)
    run_api_demo  = demo_col2.button("▶️ Run API Spec Demo", type="primary", use_container_width=True)

    if run_jira_demo:
        st.session_state["demo_jira_tcs"] = DEMO_TEST_CASES_JIRA
        content = generate_feature_file(
            DEMO_TEST_CASES_JIRA,
            DEMO_JIRA_STORY["title"],
            DEMO_JIRA_STORY["issue_key"],
            ["Fault Management"],
            include_tags=True,
            include_background=True
        )
        st.session_state["demo_jira_feature"] = content
        st.session_state.generated_features["OSS_4721_demo.feature"] = content
        st.success(f"✅ Generated {len(DEMO_TEST_CASES_JIRA)} test cases from Jira story OSS-4721")

    if run_api_demo:
        all_api_tcs = DEMO_TEST_CASES_API["POST /alarms"]
        content = generate_feature_file(
            all_api_tcs,
            "OSS Alarm API — POST /alarms",
            "OpenAPI: POST /alarms",
            ["Fault Management"],
            include_tags=True,
            include_background=True
        )
        st.session_state["demo_api_tcs"]     = all_api_tcs
        st.session_state["demo_api_feature"] = content
        st.session_state.generated_features["POST_alarms_demo.feature"] = content
        st.success(f"✅ Generated {len(all_api_tcs)} test cases from API spec")

    # ── SHOW JIRA DEMO RESULTS ────────────────────────────────────
    if "demo_jira_tcs" in st.session_state:
        st.markdown("---")
        st.markdown("### 📋 Jira Story Results — OSS-4721")

        tcs = st.session_state["demo_jira_tcs"]
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Total TCs", len(tcs))
        c2.metric("Functional", sum(1 for t in tcs if t.get("type")=="Functional"))
        c3.metric("Negative",   sum(1 for t in tcs if t.get("type")=="Negative"))
        c4.metric("Boundary",   sum(1 for t in tcs if t.get("type")=="Boundary"))

        display_tab, feature_tab, validate_tab = st.tabs(["🔍 Test Cases","📄 Feature File","✅ Validation Report"])

        with display_tab:
            display_test_cases(tcs)

        with feature_tab:
            feat = st.session_state.get("demo_jira_feature","")
            st.markdown(f'<div class="feature-box">{feat}</div>', unsafe_allow_html=True)
            st.download_button("⬇️ Download OSS_4721.feature", feat,
                               file_name="OSS_4721.feature", use_container_width=True)

        with validate_tab:
            feat = st.session_state.get("demo_jira_feature","")
            if feat:
                val_result = validate_feature_file(feat, tcs, "Jira")
                render_validation_report(val_result, "OSS-4721 Jira Story")

                # AC Coverage matrix
                st.markdown("### 📌 AC-to-TC Traceability Matrix")
                acs = [l.strip() for l in DEMO_JIRA_STORY['acceptance_criteria'].splitlines() if l.strip().startswith("AC")]
                import pandas as pd
                matrix = []
                for ac in acs:
                    ac_id = ac.split(":")[0]
                    covered_tcs = [tc["tc_id"] for tc in tcs
                                   if ac_id in tc.get("source_ac","")]
                    matrix.append({
                        "Acceptance Criteria": ac[:80]+"..." if len(ac)>80 else ac,
                        "Covered By": ", ".join(covered_tcs) if covered_tcs else "⚠️ NOT COVERED",
                        "Status": "✅ Covered" if covered_tcs else "❌ Gap"
                    })
                df = pd.DataFrame(matrix)
                st.dataframe(df, use_container_width=True,
                             column_config={"Status": st.column_config.TextColumn(width="small")})

                covered = sum(1 for m in matrix if m["Status"]=="✅ Covered")
                st.metric("AC Coverage", f"{covered}/{len(acs)} ({covered/len(acs):.0%})")

    # ── SHOW API DEMO RESULTS ─────────────────────────────────────
    if "demo_api_tcs" in st.session_state:
        st.markdown("---")
        st.markdown("### 🔌 API Spec Results — POST /alarms")

        tcs = st.session_state["demo_api_tcs"]
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Total TCs", len(tcs))
        c2.metric("Functional", sum(1 for t in tcs if t.get("type")=="Functional"))
        c3.metric("Negative",   sum(1 for t in tcs if t.get("type")=="Negative"))
        c4.metric("Boundary",   sum(1 for t in tcs if t.get("type")=="Boundary"))

        display_tab2, feature_tab2, validate_tab2 = st.tabs(["🔍 Test Cases","📄 Feature File","✅ Validation Report"])

        with display_tab2:
            display_test_cases(tcs)

        with feature_tab2:
            feat = st.session_state.get("demo_api_feature","")
            st.markdown(f'<div class="feature-box">{feat}</div>', unsafe_allow_html=True)
            st.download_button("⬇️ Download POST_alarms.feature", feat,
                               file_name="POST_alarms.feature", use_container_width=True)

        with validate_tab2:
            feat = st.session_state.get("demo_api_feature","")
            if feat:
                val_result = validate_feature_file(feat, tcs, "OpenAPI")
                render_validation_report(val_result, "POST /alarms API Spec")

                # Response code coverage matrix
                st.markdown("### 📌 HTTP Response Code Coverage Matrix")
                expected_codes = {"201":"Success","400":"Bad Request","401":"Unauthorized","409":"Conflict"}
                matrix = []
                for code, desc in expected_codes.items():
                    covered_tcs = [tc["tc_id"] for tc in tcs
                                   if any(code in str(s.get("expected","")) for s in tc.get("steps",[]))]
                    matrix.append({
                        "HTTP Status": f"{code} {desc}",
                        "Covered By": ", ".join(covered_tcs) if covered_tcs else "⚠️ NOT COVERED",
                        "Status": "✅ Covered" if covered_tcs else "❌ Gap"
                    })
                import pandas as pd
                st.dataframe(pd.DataFrame(matrix), use_container_width=True)