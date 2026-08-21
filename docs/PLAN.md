# AskMyCity --- AI Civic Action Network

## DoraHacks 2.0 --- Updated Build, Differentiation & Launch Plan

**Version:** 2.0\
**Hackathon:** DoraHacks 2.0\
**Build Phase:** 21--25 August 2026\
**Launch Phase:** 25--30 August 2026\
**Primary Pilot City:** Hyderabad\
**Demo Cities:** Bengaluru and Delhi

------------------------------------------------------------------------

# 1. Executive Summary

## The idea

**AskMyCity** is an AI-powered civic action platform that turns a photo
of a local problem into a structured, community-backed civic issue.

A citizen takes a photo of a pothole, garbage dump, broken streetlight,
water leakage, damaged road, illegal dumping site, broken signal, or
similar public problem.

AskMyCity:

1.  Understands the issue using AI vision.
2.  Captures and verifies the location.
3.  Identifies the city and likely responsible civic authority.
4.  Generates a submission-ready complaint.
5.  Checks whether the same issue has already been reported nearby.
6.  Merges duplicate reports instead of creating fragmented complaints.
7.  Lets nearby citizens confirm that they are affected.
8.  Calculates a transparent civic priority score.
9.  Publishes a public issue page and map entry.
10. Tracks the issue through a simple lifecycle.
11. Aggregates the data into a **City Pulse** dashboard.

### One-line pitch

> **One photo turns a civic problem into a verified, community-backed
> action.**

### Product positioning

AskMyCity is **not another complaint portal**.

It is an **AI layer between citizens and fragmented civic systems**.

------------------------------------------------------------------------

# 2. The Problem

India already has many civic grievance systems, but the citizen
experience remains fragmented.

A citizen often has to know:

-   Which authority owns the problem?
-   Which department handles it?
-   Which portal should be used?
-   What category should be selected?
-   What information should be included?
-   Whether somebody has already reported the same problem.
-   How serious the problem is.
-   How to follow up when nothing happens.

This creates three major problems:

### Problem 1 --- Routing friction

Citizens see the problem but often do not know the responsible
department.

### Problem 2 --- Duplicate complaints

Ten citizens can independently report the same pothole, creating ten
separate complaints instead of one stronger civic signal.

### Problem 3 --- Lack of community-level visibility

Citizens can submit individual complaints, but they rarely get a simple
public view of:

-   what problems exist nearby,
-   how many people are affected,
-   which issues are high priority,
-   which issues are being addressed,
-   which areas are repeatedly affected.

------------------------------------------------------------------------

# 3. Competitive Landscape

The civic-reporting problem is already validated. AskMyCity should **not** claim that photo reporting, GPS, maps, complaint tracking, civic routing, or AI image detection are individually new.

Our differentiation is the combination of:

- AI-first civic understanding
- Civic Portal Finder
- Structured authority routing
- Duplicate issue consolidation
- Community verification
- Explainable civic priority
- SLA-aware follow-up intelligence
- Public issue pages
- City Pulse analytics

---

## 3.1 Swachhata-MoHUA

Swachhata-MoHUA is the official Ministry of Housing and Urban Affairs civic-cleanliness platform.

### What it already has

- Photo-based reporting
- GPS/location capture
- Civic issue categories
- Routing to the concerned city corporation
- Assignment to the relevant sanitary inspector/engineer
- Status notifications
- Community voting
- Complaint reopening
- Resolution/feedback workflow
- Government ecosystem integration
- Regional-language support

### What AskMyCity adds

**AI Civic Interpreter:** photo → issue type → description → severity → confidence.

**Civic Portal Finder:** problem + location → authority → department → official channel.

**Duplicate Issue Engine:** identify nearby reports that describe the same civic problem and let citizens join one shared issue.

**Community Verification:** citizens can mark an issue as still present, work started, resolved, or incorrect/outdated.

**Civic Priority Score:** combine AI severity, citizens affected, community verification, age and safety risk.

**Civic SLA Watch:** explain the expected response window and whether follow-up is appropriate.

**AI Follow-up:** generate a structured follow-up when the available status/response information indicates that an issue needs attention.

**Important positioning:** do not claim that Swachhata cannot route complaints. It can. AskMyCity improves the citizen-side intelligence and coordination around that workflow.

---

## 3.2 IChangeMyCity

IChangeMyCity is a mature civic engagement platform with complaint reporting, location-based issues, civic agency information, status tracking and community participation.

### What it already has

- Photo reporting
- Location-based reporting
- Civic agency identification
- Complaint forwarding
- Complaint IDs
- Status tracking
- Officer/civic agency information
- Comments
- Community discussion
- Sharing
- Local civic information

### AskMyCity's change

The AI layer happens **before** community interaction:

```text
Citizen
  ↓
Photo / Text / Voice
  ↓
AI understands problem
  ↓
AI finds location
  ↓
AI finds authority
  ↓
AI checks for existing issue
  ↓
Citizen joins or creates issue
```

The community is therefore used for **issue consolidation and verification**, not just discussion.

---

## 3.3 BBMP Fix My Street

BBMP's Fix My Street supports geo-tagged civic reporting, including potholes, streetlights and garbage. It also includes citizen voting/commenting, complaint dashboards, ward/department workflows, notifications and work-status updates.

### What it already has

- Photo reporting
- GPS/geotagging
- Pothole reporting
- Streetlight reporting
- Garbage reporting
- Notifications
- Complaint dashboard
- Citizen voting
- Comments
- Ward routing
- Department transfer
- Work completion photos
- Status tracking

### AskMyCity's change

AskMyCity becomes the intelligence layer above official systems:

```text
Citizen
   ↓
AskMyCity
   ├── Understand the problem
   ├── Identify location
   ├── Find responsible authority
   ├── Find official portal/channel
   ├── Find duplicate issue
   ├── Build community signal
   └── Explain what happens next
             ↓
       Official civic system
```

---

## 3.4 BBMP PACE

PACE is a focused pothole workflow connecting citizen reports with engineers/contractors and supporting completion evidence, citizen confirmation and escalation.

### What it already has

- Photo reporting
- Pothole workflow
- Engineer routing
- Contractor routing
- Completion photo
- Citizen confirmation
- Time limits
- Escalation
- Contractor accountability workflow

### AskMyCity's change

Do not claim escalation itself is unique. Instead, generalize the intelligence layer across multiple civic categories and cities:

```text
Pothole
Garbage
Streetlight
Drainage
Water
Illegal dumping
Broken signal
Damaged road
...
```

The key promise is:

> **Find the correct civic path regardless of which city or department owns the problem.**

---

## 3.5 EyesCount

EyesCount is the most important AI-oriented competitor for this concept. It already uses visual AI to classify civic issues, geotag reports, place them on maps and provide civic transparency/report-card functionality.

### What it already has

- AI vision
- Civic issue classification
- Multiple issue types
- Geolocation
- Interactive map
- Public visibility
- City report-card concepts
- Resolution tracking
- Follow-up evidence
- AI-assisted resolution verification
- Civic intelligence data

### What this means

Do not claim:

> "AI + photo + map is unique."

It is not.

### AskMyCity's differentiation

**1. Civic Portal Finder**

AskMyCity additionally answers:

> **Which official civic system should handle this?**

```text
Photo
 ↓
Pothole
 ↓
Hyderabad
 ↓
GHMC
 ↓
Roads department
 ↓
Official grievance channel
```

**2. Authority Registry**

A structured registry maps:

```text
CITY
 ↓
ISSUE TYPE
 ↓
AUTHORITY
 ↓
DEPARTMENT
 ↓
OFFICIAL CHANNEL
```

This data is verified from official sources rather than invented by an LLM.

**3. Duplicate Issue Engine**

Instead of treating reports as independent map points:

```text
Report A ─┐
Report B ─┼──> SAME CIVIC ISSUE
Report C ─┘

31 citizens affected
Priority increases
```

**4. Community Verification**

Citizens provide evidence about whether the problem is still present.

---

## 3.6 Project Sadak and AI Pothole Systems

Project Sadak and other AI-based pothole initiatives demonstrate AI-assisted road detection, severity analysis, citizen reporting and follow-up.

### What this category already has

- AI road analysis
- Pothole detection
- Severity
- Citizen reporting
- Follow-up
- Road-focused workflows

### AskMyCity's change

Generalize the intelligence beyond roads:

- Potholes
- Garbage
- Streetlights
- Drainage
- Water leakage
- Illegal dumping
- Broken signals
- Damaged roads
- Other civic problems

Then combine classification with authority routing, duplicate consolidation, community verification, civic priority and follow-up intelligence.

---

# 4. Competitive Feature Matrix

| Capability | Swachhata | IChangeMyCity | Fix My Street | PACE | EyesCount | AskMyCity |
|---|---:|---:|---:|---:|---:|---:|
| Photo report | Yes | Yes | Yes | Yes | Yes | **Yes** |
| GPS/location | Yes | Yes | Yes | Yes | Yes | **Yes** |
| Manual categories | Yes | Yes | Yes | Yes | — | **AI-assisted** |
| AI classification | Not core | Not core | Not core | Not core | **Yes** | **Yes** |
| Authority routing | **Yes** | **Yes** | **Yes** | **Yes** | Not core | **AI + Registry** |
| Civic portal discovery | Partial | Partial | Built-in | Built-in | Not core | **Core** |
| Complaint drafting | Limited | Limited | User-driven | User-driven | Data-focused | **AI-generated** |
| Community voting | Yes | Yes | Yes | Limited | Visibility | **Yes** |
| Duplicate merging | Not core | Not core | Not core | Not core | Not core | **Core** |
| Community verification | Limited | Discussion | Voting | Resolution confirm | Resolution AI | **Core** |
| Severity | Limited | No | Limited | Operational | **AI** | **AI + community** |
| Priority score | Limited | No | Operational | Operational | Data-driven | **Explainable** |
| Public map | Some | Yes | Dashboard | Workflow | **Yes** | **Yes** |
| Public issue page | Limited | Yes | Dashboard | Limited | Map | **Core** |
| SLA monitoring | Some | Follow-up | Completion | **Yes** | Resolution | **Cross-system** |
| AI follow-up | No | Manual | No | Escalation | No | **Yes** |
| City Pulse | No | No | No | No | **Yes** | **Core** |
| Cross-city architecture | Government network | Broad | Bengaluru | Bengaluru | India ambition | **Registry-driven** |
| Web/PWA first | Partial | Web | App | App | App | **Core** |
| WhatsApp | Not core | No | No | No | No | **Stretch** |

**Competitive claim rule:** only describe a competitor as lacking a feature when reliable product evidence supports that conclusion. Otherwise use wording such as "not core," "not clearly documented," or "different focus."

---

# 5. What AskMyCity Is Actually Fixing

## Problem 1 — "I don't know where to report this."

### Existing friction

Citizens must understand which authority, department or portal owns the problem.

### AskMyCity

**Civic Portal Finder**

```text
Problem + Location
        ↓
Authority Registry
        ↓
Correct department
        ↓
Official portal/channel
```

---

## Problem 2 — "I don't know what category this is."

### Existing friction

The citizen selects a category.

### AskMyCity

```text
📸 Photo
   ↓
AI
   ↓
Garbage accumulation
94% confidence
```

The user confirms or edits the result.

---

## Problem 3 — "Someone probably already reported this."

### Existing friction

Some platforms provide voting, comments or community views, but duplicate handling is not the core workflow.

### AskMyCity

```text
Nearby existing issue found
        ↓
"Is this the same problem?"
        ↓
[ Join existing issue ]
[ Report separately ]
```

Result:

> **24 citizens affected**

instead of 24 fragmented complaints.

---

## Problem 4 — "Is the issue still there?"

### AskMyCity

Continuous community verification:

```text
Is this problem still present?

[ Still there ]
[ Work started ]
[ Resolved ]
[ Incorrect / outdated ]
```

This complements authority-side resolution status.

---

## Problem 5 — "How important is this?"

### AskMyCity

```text
AI severity
     +
citizens affected
     +
community confirmations
     +
age
     +
safety risk
     =
CIVIC PRIORITY SCORE
```

The score is explainable rather than a black-box number.

---

## Problem 6 — "What happens after I submit?"

### Existing experience

The citizen may see:

> Open

> Assigned

> Resolved

### AskMyCity

Interpret the state:

```text
Submitted             ✅
Authority identified  ✅
Department            ✅
Expected response     ⏱
Current status        🟡
Response overdue      🔴
Recommended action    🤖
```

The product explains the process instead of merely displaying a status.

---

## Problem 7 — "What do I do when nothing happens?"

AskMyCity can generate a follow-up based on:

- complaint reference,
- original issue,
- location,
- submission date,
- available response window,
- current status.

The user gets:

**[Generate follow-up]**

Then:

**[Copy] [Open official channel] [Share issue]**

---

## Problem 8 — "What is happening in my city?"

EyesCount already demonstrates the value of public civic intelligence.

AskMyCity's **City Pulse** focuses on actionable aggregation:

```text
HYDERABAD

43 open issues
18 high priority
31 overdue
108 resolved

Most affected area:
Kukatpally

Top issue:
Road infrastructure
```

The goal is not to claim public civic maps are new. The goal is to connect civic intelligence to **citizen action and official channels**.

---

# 6. AskMyCity Differentiation Stack

```text
EXISTING CIVIC SYSTEMS
        │
        ├── Reporting
        ├── Routing
        ├── Tracking
        ├── Voting
        ├── Maps
        └── Resolution workflows
                │
                ▼
          ASKMYCITY
                │
        ┌───────┴────────┐
        │                │
   AI INTELLIGENCE   COMMUNITY
        │                │
        ├── Understand   ├── Duplicate merge
        ├── Find portal  ├── Verify issue
        ├── Find agency  ├── Affected count
        ├── Generate     └── Collective signal
        └── Follow-up
                │
                ▼
          CIVIC ACTION
                │
                ▼
           CITY PULSE
```

## Six primary differentiators

### 1. Civic Portal Finder

> **Tell us the problem. We'll find the right civic system.**

### 2. AI Civic Interpreter

> **You don't need to understand government categories.**

### 3. Duplicate Issue Engine

> **Don't create complaint #38. Join the existing issue.**

### 4. Community Verification

> **AI detects it. Citizens verify it.**

### 5. Civic Priority Score

> **Priority reflects severity + people affected + evidence.**

### 6. Civic SLA Watch

> **We don't just tell you "Open." We tell you what should happen next.**

---

# 6A. Product Positioning

## What AskMyCity is NOT

- Not another standalone complaint portal
- Not a replacement for government grievance systems
- Not simply an AI image classifier
- Not simply a civic map
- Not simply a WhatsApp bot

## What AskMyCity IS

> **An AI layer that navigates India's fragmented civic systems and turns individual complaints into verified, collective civic action.**

### Primary positioning

# AskMyCity

## **Tell us the problem. We'll find the right civic path.**

---

# 6. Product User Flow

``` text
1. Open AskMyCity
        ↓
2. Take/upload photo
        ↓
3. Location captured
        ↓
4. AI identifies issue
        ↓
5. User confirms
        ↓
6. City/ward identified
        ↓
7. Authority identified
        ↓
8. Duplicate search
        ↓
     ┌───────┴───────┐
     ↓               ↓
 Existing          New
 issue             issue
     ↓               ↓
 Join/support      Create
     └───────┬───────┘
             ↓
      Priority score
             ↓
       Complaint draft
             ↓
       Action Center
             ↓
    Public issue page
             ↓
        Share / Rally
             ↓
      Community grows
```

------------------------------------------------------------------------

# 7. Core Product Screens

## Screen 1 --- Home

``` text
ASKMYCITY

What's wrong with your city?

[ 📸 Report with Photo ]

Nearby civic issues
[ Map ]
```

------------------------------------------------------------------------

## Screen 2 --- AI Analysis

``` text
🚧 POTHOLE DETECTED

Confidence: 94%
Severity: HIGH

📍 KPHB, Hyderabad

Is this correct?

[ YES ] [ EDIT ]
```

------------------------------------------------------------------------

## Screen 3 --- Existing Issue

``` text
⚠️ THIS MAY ALREADY EXIST

Pothole — KPHB Road

18m away
Reported 2 days ago

17 citizens affected

[ I'M AFFECTED TOO ]
[ REPORT SEPARATELY ]
```

------------------------------------------------------------------------

## Screen 4 --- New Issue

``` text
NEW CIVIC ISSUE

Category:
Road infrastructure

Priority:
82 / 100

Authority:
GHMC Engineering Department

[ GENERATE COMPLAINT ]
```

------------------------------------------------------------------------

## Screen 5 --- Complaint

``` text
READY TO SUBMIT

A large pothole has been identified
at the reported location...

[ COPY ]
[ OPEN OFFICIAL CHANNEL ]
[ SHARE ]
```

------------------------------------------------------------------------

## Screen 6 --- Issue Page

``` text
🚧 KPHB POTHOLE

Priority: 87 / 100

👥 31 citizens affected

STATUS
🟢 Reported
🟡 Authority identified
🔵 Awaiting action

[ I'M AFFECTED ]
[ SHARE ]
```

------------------------------------------------------------------------

## Screen 7 --- City Pulse

``` text
HYDERABAD

Civic Pulse
73 / 100

43 active issues
12 in progress
108 resolved

[ VIEW MAP ]
```

------------------------------------------------------------------------

# 8. Technical Architecture

``` text
                 WEB / PWA
                    │
                    ▼
              API Gateway
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   Auth/Profile   Reports     Location
        │           │           │
        └───────────┼───────────┘
                    ▼
              AI Service
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
   Vision LLM   Classification  Severity
        │
        ▼
    Structured JSON
        │
        ▼
 Authority Resolver
        │
        ▼
 Authority Registry
        │
        ▼
 Duplicate Engine
        │
        ▼
 Civic Issue DB
        │
    ┌───┼───────────┐
    ▼   ▼           ▼
 Map  Issue Page  City Pulse
```

------------------------------------------------------------------------

# 9. Suggested Technology Stack

## Frontend

-   React
-   Vite
-   Tailwind CSS
-   Leaflet / MapLibre
-   Responsive PWA

## Backend

-   FastAPI
-   PostgreSQL / Supabase
-   PostGIS if available

## AI

-   Vision-capable LLM
-   Structured JSON output
-   Embeddings for similarity
-   Optional image embeddings for duplicate matching

## Geolocation

-   GPS
-   OpenStreetMap / Nominatim or another geocoding provider

## Data

-   Authority Registry
-   Civic Issues
-   Users
-   Issue confirmations
-   Status events
-   City/ward metadata

## Optional

-   WhatsApp via Twilio
-   Email submission
-   Cloud storage for images

------------------------------------------------------------------------

# 10. Database Model

## users

``` text
id
name
phone/email
city
created_at
```

## civic_issues

``` text
id
category
description
image_url
latitude
longitude
city
ward
severity
priority_score
authority_id
status
created_by
created_at
updated_at
```

## issue_support

``` text
id
issue_id
user_id
verification_type
created_at
```

## authorities

``` text
id
city
department
issue_category
submission_channel
official_url
phone
source
last_verified
```

## status_events

``` text
id
issue_id
status
source
timestamp
notes
```

------------------------------------------------------------------------

# 11. Reliability Strategy

Do not claim that AI is always correct.

Every AI-generated decision should have:

-   confidence,
-   source where applicable,
-   user confirmation,
-   correction option.

Example:

``` text
AI:
Likely authority: GHMC Roads Department
Confidence: 82%

[ Confirm ] [ Change ]
```

### Authority reliability

The Authority Registry should be manually verified.

The LLM should **retrieve** authority information rather than invent it.

### City coverage

Use:

-   Hyderabad --- deep, verified pilot
-   Bengaluru --- demo/beta
-   Delhi --- demo/beta
-   Other cities --- graceful fallback

Do not claim that every municipality has been fully mapped.

------------------------------------------------------------------------

# 12. What We Should Build in 72 Hours

## P0 --- Must Have

-   Photo upload
-   GPS
-   AI classification
-   AI description
-   AI severity
-   Confidence score
-   User confirmation
-   Hyderabad Authority Registry
-   Civic issue creation
-   Duplicate detection
-   Public issue page
-   Map
-   Community "I'm affected"
-   Priority score
-   City Pulse
-   Feedback

## P1 --- Strongly Recommended

-   Bengaluru demo data
-   Delhi demo data
-   Complaint generation
-   Official authority links
-   Shareable issue card
-   Status timeline

## P2 --- Stretch

-   WhatsApp
-   Actual email submission
-   Portal automation
-   Regional voice
-   Automated escalation

## Do NOT build during the 72-hour window

-   20+ cities
-   Native Android/iOS apps
-   Complex government integrations
-   Full contractor accountability database
-   Perfect image similarity
-   Fully automated legal/government submissions
-   Complex authentication

------------------------------------------------------------------------

# 13. Revised 72-Hour Build Plan

## Day 1 --- Intelligence Foundation

### Hours 0--4

-   Repository
-   React/Vite
-   FastAPI
-   Database
-   Deployment
-   Image storage

### Hours 4--10

Build:

``` text
Photo
 ↓
Vision model
 ↓
Issue type
Description
Severity
Confidence
```

### Hours 10--16

Build:

``` text
GPS
 ↓
Reverse geocoding
 ↓
City
 ↓
Ward
```

### Hours 16--24

Build Hyderabad Authority Registry.

------------------------------------------------------------------------

# Day 2 --- Civic Intelligence

### Hours 24--32

Authority resolver:

``` text
City + Category
        ↓
Authority Registry
        ↓
Department + official channel
```

### Hours 32--40

Duplicate engine:

``` text
GPS radius
+
category
+
text similarity
```

### Hours 40--48

Community:

-   I'm affected
-   still there
-   work started
-   resolved
-   incorrect

------------------------------------------------------------------------

# Day 3 --- Product & Differentiation

### Hours 48--56

-   Public issue pages
-   Map
-   City Pulse
-   Priority scoring

### Hours 56--64

-   Complaint generator
-   Share cards
-   Mobile polish
-   Feedback

### Hours 64--72

-   Testing
-   Deployment
-   Analytics
-   Demo recording
-   Pitch preparation

------------------------------------------------------------------------

# 14. Launch Strategy --- 25--30 August

The target is not simply:

> 100 signups.

Target:

``` text
150+ visitors
        ↓
120+ users
        ↓
100+ issue interactions
        ↓
50+ returning users
        ↓
25+ feedback responses
        ↓
10+ strong testimonials
```

------------------------------------------------------------------------

# 15. User Acquisition Strategy

## Channel 1 --- Local WhatsApp Groups

Start with:

-   apartment/RWA groups,
-   college groups,
-   local community groups,
-   neighbourhood groups.

Message:

> "See a pothole, garbage dump or broken streetlight? Take one photo and
> see what AskMyCity does with it."

Do not spam groups.

------------------------------------------------------------------------

## Channel 2 --- Social Media

Create daily:

### City Pulse

> Hyderabad has 43 active civic issues this week.

### Issue stories

> 31 citizens reported the same pothole.

### AI demos

> We gave AskMyCity a photo. It identified the problem and authority in
> 7 seconds.

------------------------------------------------------------------------

## Channel 3 --- Shareable Issue Pages

Every report creates a page.

The user naturally has a reason to share:

> "This pothole is outside our apartment. Can everyone mark that they're
> affected?"

This is the primary viral loop.

------------------------------------------------------------------------

# 16. Feedback System

After each report:

``` text
Was AskMyCity useful?

👍 Yes
👎 No

What should we improve?
[ optional comment ]
```

Track:

-   completion rate,
-   report creation rate,
-   duplicate match rate,
-   community support rate,
-   share rate,
-   return rate,
-   user feedback,
-   AI correction rate.

------------------------------------------------------------------------

# 17. Hackathon Metrics

Show judges real metrics.

Example dashboard:

``` text
ASKMYCITY

Users                    127
Issues created           84
Duplicate issues found   19
Citizens joined          46
Issues verified          71
Shares                   38
Feedback responses       29

AI classification
accuracy after correction 94%

Average report creation
18 seconds
```

Do not fabricate metrics.

If some reports are seeded for demonstration, label them clearly as
**demo/seed data**.

------------------------------------------------------------------------

# 18. The Killer Demo

The demo should take less than two minutes.

## Step 1

Show a real photo of a pothole.

## Step 2

Upload it.

## Step 3

AI says:

``` text
Pothole
94% confidence
High severity
KPHB, Hyderabad
```

## Step 4

Authority:

``` text
GHMC Engineering Department
```

## Step 5

AskMyCity says:

``` text
This may already be reported.

31 citizens affected.
```

## Step 6

Click:

> **I'm affected too**

## Step 7

Priority changes:

``` text
72 → 87
```

## Step 8

Open public issue page.

## Step 9

Show City Pulse.

## Step 10

Say:

> "We didn't create another complaint form. We created an intelligence
> and coordination layer around civic problems."

------------------------------------------------------------------------

# 19. Final Differentiation

AskMyCity should not compete by claiming that existing civic platforms are broken or incapable.

Existing systems already provide important infrastructure:

- reporting,
- routing,
- tracking,
- voting,
- maps,
- official workflows,
- resolution processes.

AskMyCity adds an intelligence and coordination layer:

```text
EXISTING CIVIC SYSTEMS
        ↓
  ASKMYCITY LAYER
        ↓
Understand
Find the right portal
Find the right authority
Find duplicates
Build community evidence
Calculate priority
Explain SLA/status
Generate follow-up
        ↓
CIVIC ACTION
        ↓
CITY PULSE
```

### The six features to emphasize in judging

1. **Civic Portal Finder**
2. **AI Civic Interpreter**
3. **Duplicate Issue Engine**
4. **Community Verification**
5. **Civic Priority Score**
6. **Civic SLA Watch**

### Features to de-emphasize

- WhatsApp as a headline feature
- AI image classification as the headline innovation
- A generic civic map
- Basic complaint tracking

Those are useful product components, but the market already contains strong examples of them.

# 20. Final Product Statement

# AskMyCity

## **Tell us the problem. We'll find the right civic path.**

AskMyCity is an AI-powered civic intelligence and coordination layer.

A citizen can show a civic problem through a photo, text or voice.

AskMyCity:

1. Understands the problem.
2. Identifies the location.
3. Finds the responsible civic authority.
4. Discovers the relevant official civic channel.
5. Checks for existing nearby reports.
6. Consolidates duplicate reports.
7. Lets affected citizens verify the issue.
8. Calculates an explainable priority score.
9. Generates a structured complaint.
10. Watches the available response/SLA information.
11. Generates follow-up actions when appropriate.
12. Aggregates civic information into City Pulse.

The goal is not to replace government grievance systems.

The goal is to make fragmented civic systems **discoverable, understandable and collectively actionable**.

# 21. What We Should Claim --- and What We Should Not

## Claim

-   AI-assisted civic issue classification
-   AI-assisted authority routing
-   Community-backed issue prioritization
-   Duplicate issue consolidation
-   Public civic transparency
-   Multi-city architecture
-   City Pulse analytics

## Do NOT claim

-   Guaranteed government resolution
-   Official government affiliation
-   Complete coverage of every Indian municipality
-   Perfect AI classification
-   Automatic submission to every authority
-   Guaranteed escalation
-   Guaranteed civic response

The product should be positioned as an **independent civic-tech
platform**, unless an official integration is actually established.

------------------------------------------------------------------------

# 22. Strategic Conclusion

The original idea is viable, but the competitive landscape means the
basic workflow is not novel.

The strongest version is:

> **AskMyCity is an AI-powered civic coordination layer, not merely a
> complaint application.**

Its differentiation comes from combining:

**AI understanding + authority routing + duplicate merging + community
verification + priority scoring + public issue pages + City Pulse.**

The hackathon MVP should deeply support **Hyderabad**, demonstrate the
architecture with **Bengaluru and Delhi**, and prioritize the web/PWA
over WhatsApp.

The goal is not to prove that AskMyCity can replace government grievance
systems.

The goal is to prove that **AI can remove the friction between seeing a
civic problem and turning it into a visible, structured,
community-backed action.**

------------------------------------------------------------------------

# 23. Research Sources

1.  Swachhata-MoHUA --- official Google Play listing\
    https://play.google.com/store/apps/details?id=com.ichangemycity.swachhbharat

2.  Swachh City / Swachhata platform\
    https://www.swachh.city/

3.  IChangeMyCity FAQ\
    https://www.ichangemycity.com/faq

4.  IChangeMyCity --- Google Play\
    https://play.google.com/store/apps/details?id=com.ichangemycityjanaagraha.core

5.  BBMP Fix My Street --- official BBMP IT page\
    https://site.bbmp.gov.in/departmentwebsites/BBMPIT/fms.html

6.  Indian Express --- BBMP PACE\
    https://indianexpress.com/article/cities/bangalore/bbmp-launch-pace-new-app-report-potholes-9407166/

7.  Deccan Herald --- PACE\
    https://www.deccanherald.com/india/karnataka/bbmp-to-launch-pace-app-for-bengalurus-pothole-issues-pics-of-work-done-to-be-provided-after-complaint-3076672

8.  EyesCount --- Google Play\
    https://play.google.com/store/apps/details?id=com.eyescount

9.  EyesCount --- Apple App Store\
    https://apps.apple.com/in/app/eyescount/id6747388594

10. Project Sadak coverage\
    https://www.goodnewsnetwork.org/15-yo-creates-app-for-reporting-potholes-to-the-government-and-uses-ai-to-help-with-follow-up/

11. Recent Bengaluru AI pothole system coverage\
    Times of India / Economic Times reporting on AI pothole detection
    and contractor identification.

------------------------------------------------------------------------

# Final Recommendation

**Build AskMyCity as a web-first civic intelligence and coordination
platform.**

### P0:

**Photo → AI → Location → Authority → Duplicate → Community → Priority →
Public Issue**

### P1:

**Complaint → Share → City Pulse → Feedback**

### P2:

**WhatsApp → Email submission → Automated follow-up**

That gives the team a product that is feasible in 72 hours,
differentiated from existing civic-reporting products, and demonstrable
to judges within two minutes.
