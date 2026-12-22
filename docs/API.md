# REST API Reference

Base URL: `/api/v1`

Interactive OpenAPI/Swagger documentation is served at `/docs` and ReDoc at `/redoc`.

All endpoints except `/health`, `/auth/register`, `/auth/login`, and `/auth/password-reset/*` require:
```
Authorization: Bearer <access_token>
```

## Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/auth/register` | Register user, initialize profile/preferences/settings, return JWT |
| `POST` | `/auth/login` | Authenticate user and return JWT |
| `POST` | `/auth/logout` | Revoke active JWT (`jti` stored in `revoked_tokens`) |
| `GET` | `/auth/me` | Return authenticated user info |
| `POST` | `/auth/password-reset/request` | Issue reset token (no user enumeration) |
| `POST` | `/auth/password-reset/confirm` | Reset password with valid unexpired token |

## Resume & Candidate Profile
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/resume/upload` | Upload PDF/DOCX (`multipart/form-data`), validate magic bytes & size, parse via Agent 1 |
| `GET` | `/resume/list` | List uploaded resumes for current user |
| `GET` | `/resume/{resume_id}/download` | Download original stored resume |
| `GET` | `/resume/profile` | Get structured candidate profile (sensitive fields decrypted for owner) |
| `PUT` | `/resume/profile` | Edit candidate profile fields |

## Preferences
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/preferences` | Get job preferences |
| `PUT` | `/preferences` | Update preferred roles, locations, salary range, employment type, work mode |

## Job Discovery & Matching
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/jobs/search` | Query enabled connectors, deduplicate, compute matches, return per-source reports |
| `POST` | `/jobs/import` | Manually import a posting from LinkedIn/Naukri/Indeed/Wellfound/Internshala & score it |
| `GET` | `/jobs` | List active stored jobs with filters |
| `GET` | `/jobs/{job_id}` | Get single job details |
| `GET` | `/jobs/matches` | List current user's job matches sorted by score with filters |

## Applications & Mandatory Approval
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/applications/prepare` | Generate tailored resume (PDF+DOCX), cover letter (PDF+DOCX), & screening answers |
| `GET` | `/applications` | List all applications for current user |
| `GET` | `/applications/pending` | List applications awaiting approval |
| `GET` | `/applications/tracking` | Filter/search application history |
| `GET` | `/applications/{application_id}` | Get single application detail with approvals & documents |
| `PUT` | `/applications/{application_id}` | Edit documents/answers (**invalidates any prior approval**) |
| `POST` | `/applications/{application_id}/approve` | Record approval + SHA-256 content hash; optionally attempt authorized submit |
| `POST` | `/applications/{application_id}/submit` | Submit an approved application after verifying hash lock |
| `POST` | `/applications/{application_id}/reject` | Reject application |
| `PUT` | `/applications/{application_id}/status` | Update lifecycle status manually |
| `GET` | `/applications/{application_id}/documents/{doc_id}/download` | Download versioned PDF/DOCX artifact |

## Notifications & Settings
| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/notifications` | List user notifications (`?unread_only=true`) |
| `PUT` | `/notifications/{notification_id}/read` | Mark notification read |
| `PUT` | `/notifications/read-all` | Mark all notifications read |
| `GET` | `/settings` | Get user settings |
| `PUT` | `/settings` | Update search frequency, thresholds, and notification toggles |
| `GET` | `/settings/connectors` | Inspect honest connector authorization status |
| `GET` | `/settings/activity` | View audit activity log |
| `DELETE` | `/settings/account` | Permanently delete user account, DB records, and stored documents |
