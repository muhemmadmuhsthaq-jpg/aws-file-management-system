# AWS Cloud-Based File Management and Automated Notification System

**CloudVault AWS** is a production-style Python Flask web application for uploading files to Amazon S3, tracking automated serverless validation results in Amazon DynamoDB, and surfacing real-time pipeline status and rejection alerts through an interactive dashboard.

**Author:** Muhammad Mushthaq P  
**AWS Region:** `ap-south-1` (Mumbai)

---

## 1. Project Overview & Architecture Flow

When an administrator uploads a file through the Flask web console hosted on Amazon EC2, the file is streamed directly to Amazon S3 under the `uploads/` prefix. An S3 event notification triggers the `FileUploadProcessor` AWS Lambda function (Python 3), which validates the file format, records metadata in the `FileMetadata` DynamoDB table, and publishes an automated Amazon SNS email alert when an unsupported file is rejected. Monitoring and governance are handled by Amazon CloudWatch alarms and AWS CloudTrail.

```text
+-------------------+       uploads/<file>       +---------------------------------------+
|  EC2 (t3.micro)   | -------------------------> |  Amazon S3                            |
|  Flask Web App    | <------------------------- |  intern-file-management-mushthaq2026  |
|  (Port 5000)      |   60s SigV4 Presigned URL  |  (Versioning + SSE-S3)                |
+-------------------+                            +---------------------------------------+
         |                                                           |
         | Scan / Live Poll (/api/files)                             | S3 ObjectCreated Event
         v                                                           v
+-------------------+     Write Metadata         +---------------------------------------+
|  Amazon DynamoDB  | <------------------------- |  AWS Lambda                           |
|  FileMetadata     |                            |  FileUploadProcessor (Python 3)       |
+-------------------+                            +---------------------------------------+
                                                             |
                              +------------------------------+------------------------------+
                              | Unsupported Format                                          | Logs / Metrics / Audit
                              v                                                             v
                    +-------------------+                                         +-------------------+
                    |  Amazon SNS       |                                         |  CloudWatch Alarm |
                    |  Email Alerts     |                                         |  & AWS CloudTrail |
                    +-------------------+                                         +-------------------+
```

### End-to-End Pipeline Flow
1. **Upload (`EC2 Flask -> S3 uploads/`):** The authenticated admin uploads a file via `POST /upload`, which sanitizes the filename with `werkzeug.utils.secure_filename` and uploads it directly to `s3://intern-file-management-mushthaq2026/uploads/<filename>`.
2. **Process (`S3 -> Lambda FileUploadProcessor`):** S3 triggers the Python 3 Lambda function to inspect the uploaded object against allowed formats (`.pdf`, `.csv`, `.png`, `.jpg`, `.jpeg`).
3. **Persist (`Lambda -> DynamoDB FileMetadata`):** Lambda writes the record with `file_id`, `file_name`, `file_type`, `file_size`, `status` (`Processed` or `Rejected`), and `upload_time`.
4. **Notify & Monitor (`SNS + CloudWatch + CloudTrail`):** Rejected uploads trigger an automated Amazon SNS email notification; CloudWatch monitors execution metrics/alarms and CloudTrail audits AWS API calls.

---

## 2. AWS Services Used

| Service | Purpose in Architecture |
| :--- | :--- |
| **Custom VPC** | Isolated network environment hosting the EC2 web server with controlled security group rules. |
| **Amazon EC2 (`t3.micro`)** | Hosts the Python Flask application (`0.0.0.0:5000`) using an attached IAM Role. |
| **Amazon S3** | Stores uploaded files under `uploads/` in `intern-file-management-mushthaq2026` with **Versioning** and **SSE-S3** server-side encryption enabled. |
| **AWS IAM Roles** | Provides passwordless, key-free access via `boto3` default credential chain for EC2 (`s3:PutObject`, `s3:GetObject`, `dynamodb:Scan`) and Lambda execution. |
| **AWS Lambda (Python 3)** | Runs `FileUploadProcessor` on S3 upload events to validate formats, update DynamoDB, and trigger SNS alerts. |
| **Amazon DynamoDB** | Stores live file processing metadata in the `FileMetadata` table (`file_id`, `file_name`, `file_type`, `file_size`, `status`, `upload_time`). |
| **Amazon SNS** | Sends automated email alerts whenever an unsupported file is flagged as `Rejected`. |
| **Amazon CloudWatch** | Captures Lambda/EC2 logs and raises CloudWatch Alarms on pipeline errors or anomalies. |
| **AWS CloudTrail** | Records AWS API activity across S3, Lambda, DynamoDB, and IAM for auditing and compliance. |

---

## 3. Key Web App Features

- **Admin Authentication (`/login`, `/logout`):** Flask session-protected console; unauthenticated requests to `/` redirect to `/login` and `/api/files` returns HTTP `401`. Credentials and Flask session secret are configurable via environment variables.
- **Drag-and-Drop S3 Upload with Smart File Preview (`/upload`):** Selecting or dropping a file displays its name, formatted byte size, and a live format badge—green (`Valid format — Will be Processed`) for `.pdf`, `.csv`, `.png`, `.jpg`, `.jpeg` or red (`Unsupported format — Will trigger SNS Rejection Alert`) for other extensions—while still permitting upload to test rejection handling.
- **60-Second S3 Presigned URL Downloads (`/download/<filename>`):** Generates short-lived SigV4 presigned `get_object` URLs (`ExpiresIn=60`) for `uploads/<filename>` and redirects the browser securely without exposing bucket objects publicly.
- **5-Second Auto-Refresh Dashboard (`/api/files`):** Toggleable 5-second live polling (plus manual **Refresh**) using `fetch('/api/files')` to update KPI counters (`Total Files`, `Processed`, `Rejected`), the Donut chart, and the newest-first metadata table without reloading the page.
- **Instant Search, Status Filter & Donut Chart:** Client-side filtering by `file_id` or `file_name`, `All` / `Processed` / `Rejected` filter pills, a live Processed vs. Rejected Donut chart, and Light/Dark mode persistence.

---

## 4. Project Structure

```text
aws-file-management-system/
├── app.py                  # Flask application, AWS boto3 integration & routes
├── requirements.txt        # Python dependencies (flask, boto3, werkzeug)
├── static/
│   └── style.css           # Custom theme polish, animations & scrollbar styles
├── templates/
│   ├── login.html          # Admin sign-in page
│   └── dashboard.html      # Protected console dashboard
├── .gitignore              # Ignores __pycache__/, *.pyc, venv/, .env
└── README.md               # Project documentation
```

---

## 5. Setup & Running Instructions on EC2

### Prerequisites
- An **EC2 `t3.micro`** instance in `ap-south-1` with **Python 3** installed and outbound HTTPS access to AWS endpoints (or VPC endpoints).
- An **IAM Role** attached to the EC2 instance granting:
  - `s3:PutObject` and `s3:GetObject` on `arn:aws:s3:::intern-file-management-mushthaq2026/uploads/*`
  - `dynamodb:Scan` on `arn:aws:dynamodb:ap-south-1:<ACCOUNT_ID>:table/FileMetadata`
- Security Group inbound rule allowing TCP port `5000` (or port `80`/`443` via Nginx reverse proxy).

### Installation & Launch
1. **Clone the repository:**
   ```bash
   git clone https://github.com/muhemmadmuhsthaq-jpg/aws-file-management-system.git
   cd aws-file-management-system
   ```

2. **Create a virtual environment and install dependencies:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables (do not hardcode secrets in code):**
   ```bash
   export FLASK_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
   export ADMIN_USERNAME="<your-admin-username>"
   export ADMIN_PASSWORD="<your-strong-password>"
   ```
   > AWS access keys are **not** needed—`boto3` automatically uses the EC2 instance's IAM Role via the default credential chain.

4. **Run the Flask application:**
   ```bash
   python3 app.py
   ```
   The server binds to `0.0.0.0:5000`. Open `http://<EC2-PUBLIC-IP>:5000` in your browser.
