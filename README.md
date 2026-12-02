# AWS Cloud-Based File Management and Automated Notification System

**CloudVault AWS** is a cloud-native, event-driven file management and automated validation platform built on AWS (`ap-south-1` — Mumbai) using a Python Flask web console hosted on Amazon EC2 and a serverless processing pipeline powered by Amazon S3, AWS Lambda, Amazon DynamoDB, and Amazon SNS.

- **Author:** Muhammad Mushthaq P
- **AWS Region:** `ap-south-1` (Mumbai)
- **Full Project Report:** [documentation/project-report.pdf](documentation/project-report.pdf)

---

## 1. Project Introduction

Modern cloud applications frequently require users or administrators to upload documents and datasets, validate incoming file formats automatically, track processing metadata in real time, and trigger instant alerts whenever invalid or potentially unsafe files arrive.

**CloudVault AWS** solves this end-to-end by pairing a **Flask web application** (running on an EC2 `t3.micro` instance with an attached IAM Role) with an **event-driven serverless backend**:
1. Authorized administrators sign in and upload files to Amazon S3 (`uploads/`).
2. S3 ObjectCreated events trigger the **`FileUploadProcessor`** Python 3 AWS Lambda function.
3. Lambda validates extensions (`.pdf`, `.csv`, `.png`, `.jpg`, `.jpeg`), writes structured metadata to the **`FileMetadata`** DynamoDB table, and publishes alerts via **`FileUploadNotifications`** (Amazon SNS).
4. The Flask dashboard polls `/api/files` every 5 seconds, updates KPIs and a Donut chart, supports instant search/filtering, and serves 60-second SigV4 S3 Presigned URLs for secure file downloads.

---

## 2. Problem Statement

Traditional file-sharing setups and static servers suffer from several operational gaps:
- **No automated format enforcement:** Unsupported or risky file types sit unvalidated on storage unless checked manually.
- **Lack of centralized auditability:** Teams cannot easily view live processing status, file sizes, or upload timestamps in one place.
- **Delayed incident visibility:** Invalid uploads go unnoticed without automated alerting.
- **Credential & public-exposure risks:** Embedding static AWS access keys in application code or making S3 buckets public introduces severe security vulnerabilities.

This project eliminates static AWS credentials via **IAM Roles**, keeps S3 **private** using **60-second Presigned URLs**, automates validation and email alerting via **Lambda + SNS**, and provides full operational visibility with **CloudWatch** and **CloudTrail**.

---

## 3. AWS Services Used

| AWS Service | Configuration & Role in the System |
| :--- | :--- |
| **Amazon VPC** | Custom VPC with a Public Subnet, Internet Gateway (IGW), Route Table, and least-privilege Security Group rules. |
| **Amazon EC2 (`t3.micro`)** | Hosts the Python Flask web console (`app/app.py` on port `5000`) authenticated to AWS via an Instance Profile IAM Role. |
| **Amazon S3** | Bucket `intern-file-management-mushthaq2026` with `uploads/` prefix, **Versioning** enabled, **SSE-S3** encryption, and private access via 60s SigV4 Presigned URLs. |
| **AWS IAM Roles** | Passwordless authentication using `boto3` default credential chain for both the EC2 Role (`s3:PutObject`, `s3:GetObject`, `dynamodb:Scan`) and Lambda Role (`s3:GetObject`, `dynamodb:PutItem`, `sns:Publish`, CloudWatch Logs). |
| **AWS Lambda (Python 3)** | `FileUploadProcessor` (`lambda/file_processor.py`) triggered on S3 `uploads/` creation events to inspect files, validate extensions, log metadata, and invoke SNS. |
| **Amazon DynamoDB** | `FileMetadata` table storing `file_id`, `file_name`, `file_type`, `file_size`, `status` (`Processed` / `Rejected`), and `upload_time`. |
| **Amazon SNS** | `FileUploadNotifications` topic sending automated email alerts for processed uploads and rejected unsupported files. |
| **Amazon CloudWatch** | Captures Lambda/EC2 execution logs and triggers CloudWatch Alarms on pipeline anomalies or errors. |
| **AWS CloudTrail** | Records AWS API event history across S3, Lambda, DynamoDB, IAM, and EC2 for auditing and governance. |

---

## 4. Architecture Diagram

![AWS Cloud-Based File Management Architecture](architecture/architecture.png)

**Pipeline Flow:**
`Admin Browser` → `EC2 Flask App (app/app.py :5000)` → `Amazon S3 (intern-file-management-mushthaq2026/uploads/)` → `AWS Lambda (FileUploadProcessor)` → `Amazon DynamoDB (FileMetadata)` + `Amazon SNS (FileUploadNotifications)` + `CloudWatch Alarms & CloudTrail`

---

## 5. Repository Structure

```text
aws-file-management-system/
├── app/
│   ├── app.py                   # Flask web server, S3 upload/presigned download & /api/files
│   ├── requirements.txt         # Python dependencies (flask, boto3, werkzeug)
│   ├── static/
│   │   └── style.css            # Custom theme polish, animations & scrollbar styles
│   └── templates/
│       ├── login.html           # CloudVault AWS admin login page
│       └── dashboard.html       # Protected console with smart preview, chart & live table
├── lambda/
│   └── file_processor.py        # FileUploadProcessor AWS Lambda handler (S3 -> DynamoDB + SNS)
├── architecture/
│   └── architecture.png         # High-resolution AWS architecture diagram
├── documentation/
│   └── project-report.pdf       # Complete project documentation report
├── screenshots/                 # Day 1 - Day 6 AWS console & application screenshots
├── .gitignore                   # Excludes __pycache__/, *.pyc, venv/, .env, *.pem, *.key
└── README.md
```

---

## 6. Implementation Steps (AWS & EC2 Setup)

### Phase 1: Networking & Compute (Day 1)
1. Created a **Custom VPC** in `ap-south-1` with a Public Subnet, **Internet Gateway**, and Public Route Table (`0.0.0.0/0 -> IGW`).
2. Launched an **EC2 `t3.micro`** instance in the public subnet with a Security Group permitting TCP `5000` (Flask app) and SSH `22` scoped to the **EC2 Instance Connect Prefix List**.

### Phase 2: Storage & IAM Security (Day 2)
3. Created private S3 bucket **`intern-file-management-mushthaq2026`** with the `uploads/` folder prefix, **S3 Versioning**, and **SSE-S3** encryption.
4. Created and attached an **EC2 IAM Role** granting `s3:PutObject`, `s3:GetObject`, and `dynamodb:Scan`—no AWS access keys or `.pem` files are stored in code or the repository.

### Phase 3: Serverless Processing & Database (Day 3)
5. Created DynamoDB table **`FileMetadata`** with partition key `file_id` (String).
6. Deployed **`FileUploadProcessor`** (`lambda/file_processor.py`) using Python 3 with an execution IAM Role (`s3:GetObject`, `dynamodb:PutItem`, `sns:Publish`, CloudWatch Logs) and configured an S3 `ObjectCreated` trigger on prefix `uploads/`.

### Phase 4: Automated Alerting (Day 4)
7. Created SNS topic **`FileUploadNotifications`** and confirmed email subscriptions to deliver automated processing and rejection alerts.

### Phase 5: Flask Web Application Deployment on EC2 (Day 5)
8. Clone and run the Flask console on EC2 (no hardcoded secrets):
   ```bash
   git clone https://github.com/muhemmadmuhsthaq-jpg/aws-file-management-system.git
   cd aws-file-management-system/app

   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt

   # Configure runtime session and admin credentials via environment variables
   export FLASK_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
   export ADMIN_USERNAME="<your-admin-username>"
   export ADMIN_PASSWORD="<your-strong-password>"

   python3 app.py
   ```
   The Flask server binds to `0.0.0.0:5000`. Access `http://<EC2-PUBLIC-IP>:5000`.

### Phase 6: Monitoring & Auditing (Day 6)
9. Verified **CloudWatch Logs** and configured a **CloudWatch Alarm** for Lambda/pipeline monitoring, plus **AWS CloudTrail** event history tracking.

---

## 7. How the Application Works

1. **Admin Sign-In (`/login`, `/logout`):** Protects the dashboard via Flask session cookies (`ADMIN_USERNAME` / `ADMIN_PASSWORD` configurable via environment variables). Unauthenticated `/api/files` requests return `401 Unauthorized`.
2. **Smart File Preview & S3 Upload (`/upload`):** Selecting or dragging a file into the upload zone immediately previews its file name, formatted byte size, and a live format indicator:
   - `.pdf`, `.csv`, `.png`, `.jpg`, `.jpeg` → Green badge: **"Valid format — Will be Processed"**
   - Any other format → Red badge: **"Unsupported format — Will trigger SNS Rejection Alert"**
   - Uploads are still allowed for all file types so administrators can observe and test automated rejection + SNS alerting.
3. **Serverless Validation (`lambda/file_processor.py`):** On upload to `uploads/<secure_filename>`, Lambda inspects the object via `HeadObject`, assigns `"Processed"` or `"Rejected"`, writes the metadata record to `FileMetadata`, and publishes an email notification to `FileUploadNotifications`.
4. **Live Dashboard, Search, Filter & Donut Chart (`/`, `/api/files`):**
   - Scans DynamoDB `FileMetadata`, sorts newest-first by `upload_time`, and updates KPI counters (`Total Files`, `Processed`, `Rejected`), the **Processed vs. Rejected Donut Chart**, and the table every **5 seconds** when Auto-Refresh is enabled.
   - Instant client-side search by `file_id` or `file_name` and `All` / `Processed` / `Rejected` filter pills.
5. **Secure 60-Second Presigned Downloads (`/download/<filename>`):** Generates a temporary SigV4 S3 Presigned URL (`ExpiresIn=60`) and redirects the browser directly to S3 without making the bucket public.

---

## 8. Screenshots

### CloudVault Web Console
| Login Page | Live Dashboard |
| :---: | :---: |
| ![CloudVault Login Page](screenshots/16_Day5_CloudVault_Login_Page.png) | ![CloudVault Dashboard](screenshots/17_Day5_CloudVault_Dashboard.png) |

### AWS Infrastructure, Pipeline & Observability Gallery
<details>
<summary>View all 21 AWS Implementation Screenshots (Day 1 – Day 6)</summary>

| Day | Step | Screenshot |
| :--- | :--- | :--- |
| Day 1 | VPC & Subnets | [01_Day1_VPC_Subnets.jpg](screenshots/01_Day1_VPC_Subnets.jpg) |
| Day 1 | Internet Gateway | [02_Day1_Internet_Gateway.jpg](screenshots/02_Day1_Internet_Gateway.jpg) |
| Day 1 | Public Route Table | [03_Day1_Public_Route_Table.jpg](screenshots/03_Day1_Public_Route_Table.jpg) |
| Day 1 | EC2 Instance Running | [04_Day1_EC2_Instance_Running.png](screenshots/04_Day1_EC2_Instance_Running.png) |
| Day 2 | S3 Bucket Folders | [05_Day2_S3_Bucket_Folders.png](screenshots/05_Day2_S3_Bucket_Folders.png) |
| Day 2 | S3 Versioning | [06_Day2_S3_Versioning.png](screenshots/06_Day2_S3_Versioning.png) |
| Day 2 | IAM EC2 Role | [07_Day2_IAM_EC2_Role.jpg](screenshots/07_Day2_IAM_EC2_Role.jpg) |
| Day 2 | EC2 AWS CLI S3 Test | [08_Day2_EC2_AWS_CLI_S3_Test.png](screenshots/08_Day2_EC2_AWS_CLI_S3_Test.png) |
| Day 3 | DynamoDB Sample Item | [09_Day3_DynamoDB_Sample_Item.png](screenshots/09_Day3_DynamoDB_Sample_Item.png) |
| Day 3 | Lambda IAM Role | [10_Day3_Lambda_IAM_Role.png](screenshots/10_Day3_Lambda_IAM_Role.png) |
| Day 3 | S3 Event Trigger | [11_Day3_S3_Event_Trigger.png](screenshots/11_Day3_S3_Event_Trigger.png) |
| Day 3 | DynamoDB Processed & Rejected Items | [12_Day3_DynamoDB_Processed_Rejected.png](screenshots/12_Day3_DynamoDB_Processed_Rejected.png) |
| Day 4 | SNS Topic Confirmed | [13_Day4_SNS_Topic_Confirmed.png](screenshots/13_Day4_SNS_Topic_Confirmed.png) |
| Day 4 | Gmail SNS Alert Email | [14_Day4_Gmail_SNS_Success_Email.png](screenshots/14_Day4_Gmail_SNS_Success_Email.png) |
| Day 5 | EC2 Flask Server Running | [15_Day5_EC2_Flask_Server_Running.png](screenshots/15_Day5_EC2_Flask_Server_Running.png) |
| Day 5 | CloudVault Login Page | [16_Day5_CloudVault_Login_Page.png](screenshots/16_Day5_CloudVault_Login_Page.png) |
| Day 5 | CloudVault Dashboard | [17_Day5_CloudVault_Dashboard.png](screenshots/17_Day5_CloudVault_Dashboard.png) |
| Day 6 | CloudWatch Logs | [18_Day6_CloudWatch_Logs.png](screenshots/18_Day6_CloudWatch_Logs.png) |
| Day 6 | CloudWatch Alarm | [19_Day6_CloudWatch_Alarm.png](screenshots/19_Day6_CloudWatch_Alarm.png) |
| Day 6 | CloudTrail Event History | [20_Day6_CloudTrail_Event_History.jpg](screenshots/20_Day6_CloudTrail_Event_History.jpg) |
| Day 6 | CloudTrail Event Details | [21_Day6_CloudTrail_Event_Details.png](screenshots/21_Day6_CloudTrail_Event_Details.png) |

</details>

---

## 9. Challenges Faced & Solutions

### 1. `s3:HeadObject` IAM Permission Fix
- **Challenge:** When `FileUploadProcessor` invoked `s3_client.head_object()` to inspect uploaded file metadata (`ContentLength` and `ContentType`), Lambda threw `ClientError (403 Forbidden)` even though S3 had triggered the function.
- **Solution:** In AWS S3 IAM, `HeadObject` is authorized by the `s3:GetObject` action. Updating the Lambda execution role policy to explicitly allow `s3:GetObject` on `arn:aws:s3:::intern-file-management-mushthaq2026/uploads/*` resolved the `AccessDenied` failure immediately.

### 2. S3 Trigger Suffix Fix
- **Challenge:** Initially configuring the S3 Event Notification trigger with a suffix filter (such as `.pdf`) prevented unsupported file types (e.g., `.exe`, `.txt`, `.zip`) from invoking Lambda at all—meaning rejected files were never logged to `FileMetadata` and never triggered SNS rejection emails.
- **Solution:** Removed the S3 trigger suffix filter and scoped the trigger solely to the **`uploads/` prefix**. All uploads into `uploads/` now invoke `lambda/file_processor.py`, which evaluates the extension in Python, logs both `Processed` and `Rejected` records to DynamoDB, and fires SNS alerts for unsupported formats.

### 3. EC2 Instance Connect Prefix List Fix
- **Challenge:** Connecting to the EC2 `t3.micro` instance via browser-based **EC2 Instance Connect** timed out inside the custom VPC when SSH port `22` was locked down without AWS's Instance Connect IP range.
- **Solution:** Added an inbound Security Group rule on TCP port `22` referencing the **`ap-south-1` EC2 Instance Connect Managed Prefix List** (`com.amazonaws.ap-south-1.ec2-instance-connect`), enabling secure browser SSH access without exposing port `22` to `0.0.0.0/0`.
