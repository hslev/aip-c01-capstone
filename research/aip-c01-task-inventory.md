# AIP-C01 task inventory: domains, task statements, skills, services

Answers issue #2: the full task/skill outline of the **AWS Certified Generative AI Developer – Professional (AIP-C01)** exam guide, with the AWS services each skill names, plus the in-scope and out-of-scope service lists. Use it to map the capstone project against the exam and to seed the local `.study/` coverage tracker.

- **Source:** the official AWS exam guide, retrieved 2026-12-16. Every fact below comes from these pages; the guide also publishes each page as `.md`.
  - Overview: <https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01.html>
  - Domains: `…/ai-professional-01-domain1.html` through `…-domain5.html`
  - Technologies and concepts: `…/ai-professional-01-technologies-concepts.html`
  - Service-name mentions: `…/ai-professional-01-service-mentions.html`
  - In-scope services: `…/aip-01-in-scope-services.html`
  - Out-of-scope services: `…/aip-01-out-of-scope-services.html`
- **Skill wording:** each skill is summarized below. The "Named in the guide" column keeps the guide's own examples (services, features, techniques). The guide calls every example list non-exhaustive ("for example, by using…").

## Exam facts (overview page)

| Item | Value |
|---|---|
| Scored questions | 65 |
| Unscored questions | 10 (not identified on the exam) |
| Question types | Multiple choice (1 of 4); multiple response (2+ of 5+, all must be correct) |
| Scoring | Scaled 100–1,000; pass mark **750**; compensatory (you pass on the overall score, not per domain) |
| Target candidate | 2+ years building production apps on AWS or open source, general AI/ML or data-engineering experience, 1+ year hands-on GenAI |
| Out-of-scope job tasks | Model development and training; advanced ML techniques; data engineering and feature engineering |

| Domain | Weight | Tasks | Skills | Approx. scored Qs (of 65) |
|---|---|---|---|---|
| D1 FM Integration, Data Management, and Compliance | 31% | 6 | 28 | ~20 |
| D2 Implementation and Integration | 26% | 5 | 25 | ~17 |
| D3 AI Safety, Security, and Governance | 20% | 4 | 15 | ~13 |
| D4 Operational Efficiency and Optimization for GenAI Applications | 12% | 3 | 16 | ~8 |
| D5 Testing, Validation, and Troubleshooting | 11% | 2 | 14 | ~7 |
| **Total** | 100% | **20** | **98** | 65 |

The question counts are my own arithmetic (weight × 65), not AWS figures.

## Domain 1: Foundation Model Integration, Data Management, and Compliance (31%)

### Task 1.1: Analyze requirements and design GenAI solutions
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.1.1 | Architectural designs that fit business needs and technical constraints | FM choice, integration patterns, deployment strategies |
| 1.1.2 | Technical PoCs to validate feasibility, performance, and business value | Amazon Bedrock |
| 1.1.3 | Standardized components for consistent implementation | AWS Well-Architected Framework, AWS WA Tool Generative AI Lens |

### Task 1.2: Select and configure FMs
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.2.1 | Assess and choose FMs for the use case | Performance benchmarks, capability analysis, limitation evaluation |
| 1.2.2 | Dynamic model selection and provider switching without code changes | AWS Lambda, Amazon API Gateway, AWS AppConfig |
| 1.2.3 | Resilient AI systems during service disruptions | AWS Step Functions circuit breaker, Amazon Bedrock Cross-Region Inference, cross-Region model deployment, graceful degradation |
| 1.2.4 | Deploy customized FMs and manage their lifecycle | Amazon SageMaker AI (fine-tuned model deployment), LoRA/adapters, SageMaker Model Registry, automated deployment pipelines, rollback, model retirement |

### Task 1.3: Implement data validation and processing pipelines for FM consumption
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.3.1 | Data validation workflows for FM input quality | AWS Glue Data Quality, SageMaker Data Wrangler, Lambda, Amazon CloudWatch metrics |
| 1.3.2 | Process text, image, audio, and tabular data for FMs | Bedrock multimodal models, SageMaker Processing, Amazon Transcribe ("AWS Transcribe" in the guide), multimodal pipelines |
| 1.3.3 | Format input to model-specific requirements | JSON for Bedrock API requests, structured data for SageMaker AI endpoints, conversation formatting |
| 1.3.4 | Improve input data quality | Bedrock (reformat text), Amazon Comprehend (entity extraction), Lambda (normalization) |

### Task 1.4: Design and implement vector store solutions
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.4.1 | Vector database architectures for FM augmentation | Amazon Bedrock Knowledge Bases (hierarchical organization), Amazon OpenSearch Service + Neural plugin, Amazon RDS + Amazon S3 document repositories, Amazon DynamoDB (metadata and embeddings) |
| 1.4.2 | Metadata frameworks for search precision | S3 object metadata, custom attributes, tagging for domain classification |
| 1.4.3 | High-performance vector search at scale | OpenSearch sharding, multi-index, hierarchical indexing |
| 1.4.4 | Integration components to connect to data sources | Document management systems, knowledge bases, internal wikis (no service named) |
| 1.4.5 | Keep vector stores current | Incremental updates, real-time change detection, automated sync, scheduled refresh |

### Task 1.5: Design retrieval mechanisms for FM augmentation
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.5.1 | Document segmentation (chunking) | Bedrock chunking, Lambda fixed-size chunking, hierarchical chunking |
| 1.5.2 | Choose and configure embeddings | Amazon Titan embeddings (dimensionality, domain fit), Bedrock embedding models, Lambda batch embedding |
| 1.5.3 | Deploy vector search | OpenSearch Service vector search, Amazon Aurora + pgvector, Bedrock Knowledge Bases managed vector store |
| 1.5.4 | Advanced search for relevance | OpenSearch semantic search, hybrid (keyword + vector) search, Bedrock reranker models |
| 1.5.5 | Query handling | Bedrock (query expansion), Lambda (query decomposition), Step Functions (query transformation) |
| 1.5.6 | Consistent access to retrieval for FMs | Function calling, Model Context Protocol (MCP) clients, standardized retrieval APIs |

### Task 1.6: Implement prompt engineering strategies and governance for FM interactions
| Skill | Summary | Named in the guide |
|---|---|---|
| 1.6.1 | Instruction frameworks that control FM behavior | Amazon Bedrock Prompt Management (role definitions), Amazon Bedrock Guardrails, response templates |
| 1.6.2 | Interactive systems that maintain context | Step Functions (clarification workflows), Comprehend (intent recognition), DynamoDB (conversation history) |
| 1.6.3 | Prompt management and governance | Bedrock Prompt Management (parameterized templates, approval workflows), S3 (template repo), AWS CloudTrail (usage), CloudWatch Logs (access) |
| 1.6.4 | Prompt QA | Lambda (output verification), Step Functions (edge-case testing), CloudWatch (prompt regression) |
| 1.6.5 | Iterative prompt refinement | Structured inputs, output format specs, chain-of-thought, feedback loops |
| 1.6.6 | Complex prompt systems | Amazon Bedrock Prompt Flows (sequential chains, conditional branching, reusable components, pre/post-processing) |

## Domain 2: Implementation and Integration (26%)

### Task 2.1: Implement agentic AI solutions and tool integrations
| Skill | Summary | Named in the guide |
|---|---|---|
| 2.1.1 | Autonomous agents with memory and state management | Strands Agents, AWS Agent Squad (multi-agent), MCP |
| 2.1.2 | Structured reasoning | Step Functions (ReAct, chain-of-thought) |
| 2.1.3 | Safeguarded agent workflows | Step Functions (stopping conditions), Lambda (timeouts), IAM policies (resource boundaries), circuit breakers |
| 2.1.4 | Coordinating multiple models | Specialized FMs, ensemble aggregation, model selection frameworks |
| 2.1.5 | Human-in-the-loop collaboration | Step Functions (review/approval), API Gateway (feedback collection), human augmentation patterns |
| 2.1.6 | Reliable tool integrations | Strands API (custom behaviors), standardized function definitions, Lambda (error handling, parameter validation) |
| 2.1.7 | Model extension frameworks | Lambda (stateless MCP servers), Amazon ECS (complex MCP servers), MCP client libraries |

### Task 2.2: Implement model deployment strategies
| Skill | Summary | Named in the guide |
|---|---|---|
| 2.2.1 | Deploy FMs to fit the application's needs | Lambda (on-demand invocation), Bedrock provisioned throughput, SageMaker AI endpoints (hybrid) |
| 2.2.2 | LLM-specific deployment challenges | Container deployments tuned for memory, GPU, and token capacity; model loading strategies |
| 2.2.3 | Balance performance and resources | Model selection, smaller pre-trained models, API-based model cascading |

### Task 2.3: Design and implement enterprise integration architectures
| Skill | Summary | Named in the guide |
|---|---|---|
| 2.3.1 | Enterprise connectivity | API integration with legacy systems, event-driven loose coupling, data sync |
| 2.3.2 | Add GenAI to existing apps | API Gateway (microservices), Lambda (webhooks), Amazon EventBridge |
| 2.3.3 | Secure access frameworks | Identity federation, RBAC for model and data access, least-privilege FM API access |
| 2.3.4 | Data compliance across environments and jurisdictions | AWS Outposts, AWS Wavelength, secure cloud-to-on-premises routing |
| 2.3.5 | CI/CD and GenAI gateway architectures | AWS CodePipeline, AWS CodeBuild, automated tests with security scans and rollback, central abstraction layer |

### Task 2.4: Implement FM API integrations
| Skill | Summary | Named in the guide |
|---|---|---|
| 2.4.1 | Flexible model interaction (sync and async) | Bedrock APIs, AWS SDKs + Amazon SQS (async), API Gateway (request validation) |
| 2.4.2 | Real-time streaming | Bedrock streaming APIs, WebSockets / server-sent events, API Gateway chunked transfer encoding |
| 2.4.3 | Resilient FM systems | AWS SDK exponential backoff, API Gateway rate limiting, fallbacks, AWS X-Ray |
| 2.4.4 | Model routing | Static routing in code, Step Functions content-based routing, metric-based routing, API Gateway request transformations |

### Task 2.5: Implement application integration patterns and development tools
| Skill | Summary | Named in the guide |
|---|---|---|
| 2.5.1 | GenAI-specific FM API interfaces | API Gateway (streaming), token limit management, retries for model timeouts |
| 2.5.2 | Accessible AI interfaces | AWS Amplify (declarative UI), OpenAPI (API-first), Bedrock Prompt Flows (no-code) |
| 2.5.3 | Enhance business systems | Lambda (CRM), Step Functions (document processing), **Amazon Bedrock Data Automation** |
| 2.5.4 | Developer productivity | Amazon Q Developer (code generation and refactoring, AI component testing) |
| 2.5.5 | Advanced GenAI apps and orchestration | Strands Agents, AWS Agent Squad, Step Functions (agent patterns), Bedrock (prompt chaining) |
| 2.5.6 | Troubleshooting efficiency | CloudWatch Logs Insights (prompts and responses), X-Ray (FM call tracing), Q Developer (error patterns) |

## Domain 3: AI Safety, Security, and Governance (20%)

### Task 3.1: Implement input and output safety controls
| Skill | Summary | Named in the guide |
|---|---|---|
| 3.1.1 | Filter harmful inputs | Bedrock guardrails, Step Functions + Lambda custom moderation, real-time validation |
| 3.1.2 | Prevent harmful outputs | Bedrock guardrails, FM-based toxicity evaluation, **text-to-SQL transformations for deterministic results** |
| 3.1.3 | Reduce hallucinations | Bedrock Knowledge Base grounding and fact-checking, confidence scoring, semantic similarity, JSON Schema structured outputs |
| 3.1.4 | Defense in depth | Comprehend pre-processing filters, Bedrock model-based guardrails, Lambda post-processing, API Gateway response filtering |
| 3.1.5 | Adversarial threat detection | Prompt-injection and jailbreak detection, input sanitization, safety classifiers, automated adversarial testing |

### Task 3.2: Implement data security and privacy controls
| Skill | Summary | Named in the guide |
|---|---|---|
| 3.2.1 | Protected AI environments | VPC endpoints, IAM policies, **AWS Lake Formation** (granular data access), CloudWatch (access monitoring) |
| 3.2.2 | Privacy-preserving systems | Comprehend + Amazon Macie (PII detection), Bedrock data privacy features, Bedrock guardrails, S3 Lifecycle (retention) |
| 3.2.3 | Privacy-focused AI | Data masking, Comprehend PII detection, anonymization, Bedrock guardrails |

### Task 3.3: Implement AI governance and compliance mechanisms
| Skill | Summary | Named in the guide |
|---|---|---|
| 3.3.1 | Regulatory compliance frameworks | SageMaker AI programmatic model cards, AWS Glue (data lineage), metadata tagging, CloudWatch Logs (decision logs) |
| 3.3.2 | Data source traceability | AWS Glue Data Catalog, source-attribution tagging, CloudTrail audit logging |
| 3.3.3 | Organizational governance | Frameworks aligned to policy, regulation, and responsible AI (no service named) |
| 3.3.4 | Continuous monitoring and governance controls | Automated misuse, drift, and policy-violation detection; bias drift monitoring; alerting and remediation; token-level redaction; response logging; output policy filters |

### Task 3.4: Implement responsible AI principles
| Skill | Summary | Named in the guide |
|---|---|---|
| 3.4.1 | Transparency | User-facing reasoning displays, CloudWatch confidence metrics, source attribution, Bedrock agent tracing |
| 3.4.2 | Fairness evaluation | CloudWatch fairness metrics, Bedrock Prompt Management + Prompt Flows (A/B testing), Bedrock LLM-as-a-judge |
| 3.4.3 | Policy-compliant AI | Bedrock guardrails, model cards, Lambda automated compliance checks |

## Domain 4: Operational Efficiency and Optimization for GenAI Applications (12%)

### Task 4.1: Implement cost optimization and resource efficiency strategies
| Skill | Summary | Named in the guide |
|---|---|---|
| 4.1.1 | Token efficiency | Token estimation and tracking, context-window optimization, prompt compression, context pruning, response limits |
| 4.1.2 | Cost-effective model selection | Cost/capability tradeoffs, tiered FMs by query complexity, price-performance measurement |
| 4.1.3 | Throughput and utilization | Batching, capacity planning, auto-scaling, provisioned throughput optimization |
| 4.1.4 | Caching | Semantic caching, result fingerprinting, edge caching, deterministic request hashing, prompt caching |

### Task 4.2: Optimize application performance
| Skill | Summary | Named in the guide |
|---|---|---|
| 4.2.1 | Latency/cost tradeoffs | Pre-computation, latency-optimized Bedrock models, parallel requests, streaming, benchmarking |
| 4.2.2 | Retrieval performance | Index optimization, query preprocessing, hybrid search with custom scoring |
| 4.2.3 | FM throughput | Token processing optimization, batch inference, concurrent invocation management |
| 4.2.4 | Tune FM results | Model-specific parameters, A/B testing, temperature and top-k/top-p |
| 4.2.5 | Resource allocation for FM workloads | Token capacity planning, prompt/completion utilization monitoring, GenAI-tuned auto-scaling |
| 4.2.6 | System performance | API call profiling, vector query optimization, LLM latency reduction, efficient service communication |

### Task 4.3: Implement monitoring systems for GenAI applications
| Skill | Summary | Named in the guide |
|---|---|---|
| 4.3.1 | Holistic observability | Operational metrics, tracing, FM interaction tracing, business metrics dashboards |
| 4.3.2 | GenAI KPIs | CloudWatch (token usage, prompt effectiveness, hallucination rate, response quality), anomaly detection, **Amazon Bedrock Model Invocation Logs**, cost anomaly detection |
| 4.3.3 | Actionable observability | Dashboards, compliance monitoring, forensic audit logging, user interaction tracking |
| 4.3.4 | Tool performance | Call pattern tracking, tool-calling observability, multi-agent coordination tracking, usage baselines |
| 4.3.5 | Vector store operations | Vector DB performance monitoring, automated index optimization, data quality validation |
| 4.3.6 | GenAI failure modes | Golden datasets (hallucination detection), output diffing, reasoning path tracing |

## Domain 5: Testing, Validation, and Troubleshooting (11%)

### Task 5.1: Implement evaluation systems for GenAI
| Skill | Summary | Named in the guide |
|---|---|---|
| 5.1.1 | Output quality frameworks | Relevance, factual accuracy, consistency, and fluency metrics |
| 5.1.2 | Systematic model evaluation | **Amazon Bedrock Model Evaluations**, A/B and canary testing, multi-model evaluation, cost/latency/quality analysis |
| 5.1.3 | User-centered evaluation | Feedback interfaces, ratings, annotation workflows |
| 5.1.4 | Quality assurance processes | Continuous evaluation, output regression tests, automated deployment quality gates |
| 5.1.5 | Multi-perspective assessment | RAG evaluation, LLM-as-a-Judge, human feedback collection |
| 5.1.6 | Retrieval quality testing | Relevance scoring, context matching, retrieval latency |
| 5.1.7 | Agent performance | Task completion rate, tool-use effectiveness, **Amazon Bedrock Agent evaluations**, multi-step reasoning quality |
| 5.1.8 | Stakeholder reporting | Visualization, automated reports, model comparison visuals |
| 5.1.9 | Deployment validation | Synthetic user workflows, hallucination-rate and semantic-drift checks, consistency checks |

### Task 5.2: Troubleshoot GenAI applications
| Skill | Summary | Named in the guide |
|---|---|---|
| 5.2.1 | Content handling issues | Context-window overflow diagnostics, dynamic chunking, prompt design, truncation analysis |
| 5.2.2 | FM integration issues | Error logging, request validation, response analysis |
| 5.2.3 | Prompt engineering problems | Prompt testing frameworks, version comparison, systematic refinement |
| 5.2.4 | Retrieval issues | Relevance analysis, embedding quality diagnostics, drift monitoring, chunking remediation, vector search tuning |
| 5.2.5 | Prompt maintenance | Template testing, CloudWatch Logs (prompt confusion), X-Ray (prompt observability), schema validation |

## Service → skills cross-reference (services named in skill text)

This shows which services carry the most exam weight according to the guide's own examples. Counts are skills that name the service, including its sub-features.

| Service / feature | Skills that name it |
|---|---|
| Amazon Bedrock (core, APIs, multimodal, embeddings, reranker, streaming, provisioned throughput, Cross-Region Inference, latency-optimized models, data privacy, agent tracing, LLM-as-a-judge) | 1.1.2, 1.2.3, 1.3.2, 1.3.3, 1.3.4, 1.5.1, 1.5.2, 1.5.4, 1.5.5, 2.2.1, 2.4.1, 2.4.2, 2.5.5, 3.1.4, 3.2.2, 3.4.1, 3.4.2, 4.2.1 |
| Bedrock Guardrails | 1.6.1, 3.1.1, 3.1.2, 3.2.2, 3.2.3, 3.4.3 |
| Bedrock Knowledge Bases | 1.4.1, 1.5.3, 3.1.3 |
| Bedrock Prompt Management | 1.6.1, 1.6.3, 3.4.2 |
| Bedrock Prompt Flows | 1.6.6, 2.5.2, 3.4.2 |
| Bedrock Data Automation | 2.5.3 |
| Bedrock Model Evaluations / Agent evaluations | 5.1.2, 5.1.7 |
| Bedrock Model Invocation Logs | 4.3.2 |
| AWS Lambda | 1.2.2, 1.3.1, 1.3.4, 1.5.1, 1.5.2, 1.5.5, 1.6.4, 2.1.3, 2.1.6, 2.1.7, 2.2.1, 2.3.2, 2.5.3, 3.1.1, 3.1.4, 3.4.3 |
| AWS Step Functions | 1.2.3, 1.5.5, 1.6.2, 1.6.4, 2.1.2, 2.1.3, 2.1.5, 2.4.4, 2.5.3, 2.5.5, 3.1.1 |
| Amazon API Gateway | 1.2.2, 2.1.5, 2.3.2, 2.4.1, 2.4.2, 2.4.3, 2.4.4, 2.5.1, 3.1.4 |
| Amazon CloudWatch / Logs / Logs Insights | 1.3.1, 1.6.3, 1.6.4, 2.5.6, 3.2.1, 3.3.1, 3.4.1, 3.4.2, 4.3.2, 5.2.5 |
| Amazon Comprehend | 1.3.4, 1.6.2, 3.1.4, 3.2.2, 3.2.3 |
| Amazon SageMaker AI (endpoints, Model Registry, Data Wrangler, Processing, model cards) | 1.2.4, 1.3.1, 1.3.2, 1.3.3, 2.2.1, 3.3.1 |
| Amazon OpenSearch Service | 1.4.1, 1.4.3, 1.5.3, 1.5.4 |
| AWS X-Ray | 2.4.3, 2.5.6, 5.2.5 |
| Amazon S3 (object metadata, template repo, Lifecycle) | 1.4.1, 1.4.2, 1.6.3, 3.2.2 |
| Amazon DynamoDB | 1.4.1, 1.6.2 |
| AWS Glue (Data Quality, Data Catalog, lineage) | 1.3.1, 3.3.1, 3.3.2 |
| AWS CloudTrail | 1.6.3, 3.3.2 |
| IAM | 2.1.3, 3.2.1 |
| Strands Agents / Strands API | 2.1.1, 2.1.6, 2.5.5 |
| AWS Agent Squad | 2.1.1, 2.5.5 |
| Model Context Protocol (MCP) | 1.5.6, 2.1.1, 2.1.7 |
| Amazon Q Developer | 2.5.4, 2.5.6 |
| Amazon Titan (embeddings) | 1.5.2 |
| Amazon Aurora (pgvector) | 1.5.3 |
| Amazon RDS | 1.4.1 |
| AWS AppConfig | 1.2.2 |
| Amazon Transcribe | 1.3.2 |
| Amazon SQS | 2.4.1 |
| Amazon EventBridge | 2.3.2 |
| Amazon ECS | 2.1.7 |
| AWS Amplify | 2.5.2 |
| AWS CodePipeline, AWS CodeBuild | 2.3.5 |
| AWS Outposts, AWS Wavelength | 2.3.4 |
| Amazon Macie | 3.2.2 |
| AWS Lake Formation | 3.2.1 |
| Amazon VPC (VPC endpoints) | 3.2.1 |
| AWS Well-Architected Tool (Generative AI Lens) | 1.1.3 |

### Mismatches between the skill text and the service lists

- **Named in skills but missing from the in-scope list:** Strands Agents, AWS Agent Squad, MCP (open-source frameworks and a protocol, not AWS services), and **AWS Lake Formation** (3.2.1). Bedrock sub-features (Guardrails, Data Automation, Model Evaluations, Model Invocation Logs, Cross-Region Inference) are covered by the "Amazon Bedrock" entry. Bedrock Knowledge Bases, Prompt Management, and Prompt Flows have their own entries.
- **In scope but never named in a skill.** These can still show up in questions, often as distractors or alternatives: Athena, EMR, Kinesis, MSK, Quick Sight, AppFlow, SNS, App Runner, EC2, Lambda@Edge, ECR, EKS, Fargate, Amazon Connect, DocumentDB, DynamoDB Streams, ElastiCache, Neptune, CDK, CLI, CloudFormation, CodeArtifact, CodeDeploy, Kiro, **Amazon Augmented AI**, **Amazon Bedrock AgentCore**, Kendra, Lex, Q Business, Q Business Apps, Amazon Quick, Rekognition, SageMaker Clarify / Ground Truth / JumpStart / Model Monitor / Neo / Unified Studio, **Amazon Textract**, Auto Scaling, Chatbot, CloudWatch Synthetics, Cost Anomaly Detection, Cost Explorer, Managed Grafana, Service Catalog, Systems Manager, DataSync, Transfer Family, AppSync, CloudFront, ELB, Global Accelerator, PrivateLink, Route 53, **Amazon Cognito**, Encryption SDK, IAM Access Analyzer, IAM Identity Center, KMS, Secrets Manager, WAF, EBS, EFS, S3 Intelligent-Tiering, S3 Cross-Region Replication.
- **Amazon S3 Vectors** is not on either list and not named in any skill.

## Technologies and concepts that might appear (verbatim list)

RAG · Vector databases and embeddings · Prompt engineering and management · FM integration · Agentic AI systems · Responsible AI practices · Content safety and moderation · Model evaluation and validation · Cost optimization for AI workloads · Performance tuning for AI applications · Monitoring and observability for AI systems · Security and governance for AI applications · API design and integration patterns · Event-driven architectures · Serverless computing · Container orchestration · Infrastructure as code (IaC) · CI/CD for AI applications · Hybrid cloud architectures · Enterprise system integration

Service-name note: the exam uses official short names (for example, Amazon SNS). In-exam Help maps short names to full names. Out-of-scope services on AWS's short-name list will not appear.

## In-scope AWS services (full list, guide categories)

- **Analytics:** Amazon Athena; Amazon EMR; AWS Glue; Amazon Kinesis; Amazon OpenSearch Service; Amazon Quick Sight; Amazon MSK
- **Application Integration:** Amazon AppFlow; AWS AppConfig; Amazon EventBridge; Amazon SNS; Amazon SQS; AWS Step Functions
- **Compute:** AWS App Runner; Amazon EC2; AWS Lambda; AWS Lambda@Edge; AWS Outposts; AWS Wavelength
- **Containers:** Amazon ECR; Amazon ECS; Amazon EKS; AWS Fargate
- **Customer Engagement:** Amazon Connect
- **Database:** Amazon Aurora; Amazon DocumentDB; Amazon DynamoDB; Amazon DynamoDB Streams; Amazon ElastiCache; Amazon Neptune; Amazon RDS
- **Developer Tools:** AWS Amplify; AWS CDK; AWS CLI; AWS CloudFormation; AWS CodeArtifact; AWS CodeBuild; AWS CodeDeploy; AWS CodePipeline; Kiro; AWS Tools and SDKs; AWS X-Ray
- **Machine Learning:** Amazon Augmented AI; Amazon Bedrock; Amazon Bedrock AgentCore; Amazon Bedrock Knowledge Bases; Amazon Bedrock Prompt Management; Amazon Bedrock Prompt Flows; Amazon Comprehend; Amazon Kendra; Amazon Lex; Amazon Q Business; Amazon Q Business Apps; Amazon Q Developer; Amazon Quick; Amazon Rekognition; Amazon SageMaker AI; Amazon SageMaker Clarify; Amazon SageMaker Data Wrangler; Amazon SageMaker Ground Truth; Amazon SageMaker JumpStart; Amazon SageMaker Model Monitor; Amazon SageMaker Model Registry; Amazon SageMaker Neo; Amazon SageMaker Processing; Amazon SageMaker Unified Studio; Amazon Textract; Amazon Titan; Amazon Transcribe
- **Management and Governance:** AWS Auto Scaling; AWS Chatbot; AWS CloudTrail; Amazon CloudWatch; Amazon CloudWatch Logs; Amazon CloudWatch Synthetics; AWS Cost Anomaly Detection; AWS Cost Explorer; Amazon Managed Grafana; AWS Service Catalog; AWS Systems Manager; AWS Well-Architected Tool
- **Migration and Transfer:** AWS DataSync; AWS Transfer Family
- **Networking and Content Delivery:** Amazon API Gateway; AWS AppSync; Amazon CloudFront; Elastic Load Balancing (ELB); AWS Global Accelerator; AWS PrivateLink; Amazon Route 53; Amazon VPC
- **Security, Identity, and Compliance:** Amazon Cognito; AWS Encryption SDK; IAM; IAM Access Analyzer; IAM Identity Center; AWS KMS; Amazon Macie; AWS Secrets Manager; AWS WAF
- **Storage:** Amazon EBS; Amazon EFS; Amazon S3; Amazon S3 Intelligent-Tiering; Amazon S3 Lifecycle policies; Amazon S3 Cross-Region Replication

(106 entries; the guide calls the list non-exhaustive and subject to change.)

## Out-of-scope AWS services (full list, guide categories)

- **Application Integration:** Amazon MQ
- **Analytics:** AWS Clean Rooms; AWS Data Exchange; Amazon DataZone; Amazon FinSpace
- **Blockchain:** Amazon Managed Blockchain (AMB)
- **Business Applications:** Alexa for Business; Amazon Chime; AWS Wickr; Amazon WorkDocs; Amazon WorkMail
- **Cloud Financial Management:** AWS Budgets; AWS Cost and Usage Report; Reserved Instance reports; AWS Savings Plans
- **Compute:** AWS Batch; Amazon EC2 Image Builder; Amazon ECS Anywhere; Amazon EKS Anywhere; AWS Elastic Beanstalk; Amazon Lightsail; AWS Local Zones; AWS Serverless Application Repository
- **Containers:** AWS App2Container; AWS Copilot; Red Hat OpenShift Service on AWS (ROSA)
- **Customer Engagement:** Amazon SES
- **Database:** Amazon Keyspaces; Amazon QLDB; **Amazon Redshift**; Amazon Timestream
- **Developer Tools:** AWS Cloud9; AWS CloudShell; Amazon CodeGuru; AWS CodeStar; Amazon Corretto
- **End User Computing:** Amazon AppStream 2.0; Amazon WorkLink; Amazon WorkSpaces; Amazon WorkSpaces Web
- **Frontend Web and Mobile:** AWS Device Farm; Amazon Location Service; Amazon Pinpoint
- **Game Development:** Amazon GameLift; Amazon Lumberyard
- **IoT:** AWS IoT 1-Click; IoT Analytics; IoT Button; IoT Core; IoT Device Defender; IoT Device Management; IoT Events; IoT FleetWise; IoT Greengrass; IoT SiteWise; IoT TwinMaker
- **Management and Governance:** AWS Console Mobile Application; AWS Health Dashboard; AWS License Manager; AWS Proton; AWS Trusted Advisor
- **Machine Learning:** AWS DeepComposer; AWS DeepRacer; Amazon DevOps Guru; Amazon Forecast; Amazon Fraud Detector; Amazon HealthLake; Amazon Lookout for Equipment / Metrics / Vision; Amazon Monitron; AWS Panorama
- **Media Services:** Amazon Elastic Transcoder; AWS Elemental MediaConnect / MediaConvert / MediaLive / MediaPackage / MediaStore / MediaTailor; Amazon IVS; Amazon Kinesis Video Streams; Amazon Nimble Studio
- **Migration and Transfer:** AWS Application Discovery Service; AWS Application Migration Service; CloudEndure Migration; AWS Migration Hub; AWS Snow Family
- **Networking and Content Delivery:** AWS App Mesh; AWS Cloud Map; AWS Direct Connect; AWS Private 5G; AWS Transit Gateway; AWS VPN
- **Quantum:** Amazon Braket · **Robotics:** AWS RoboMaker · **Satellite:** AWS Ground Station

## Implications for the capstone (for later tickets)

These are inferences from the lists above, not AWS statements.

- **The claims/document half fits the guide's examples well:** Bedrock Data Automation and Step Functions document processing (2.5.3), Comprehend/Macie PII handling (3.2.x), Step Functions human review (2.1.5), and Amazon Augmented AI and Textract are in scope.
- **Query/analytics half:** text-to-SQL appears in 3.1.2. **Amazon Redshift is out of scope**, so a warehouse-backed semantic layer would teach off-exam material. Athena, Aurora, RDS, and DynamoDB are in scope, and Quick Sight / Amazon Quick are in scope for dashboards. RBAC maps to 2.3.3, and Lake Formation to 3.2.1.
- **Vector store:** S3 Vectors (the learner's prior experience) is not named anywhere. The named options are Bedrock Knowledge Bases, OpenSearch Service, Aurora pgvector, and RDS/DynamoDB for metadata.
- **Agents:** Strands Agents, Agent Squad, and MCP (Lambda or ECS MCP servers) are named in skills. Bedrock AgentCore is in scope but never named in a skill.
- **Cost tooling:** Cost Explorer and Cost Anomaly Detection are in scope; **AWS Budgets is out of scope**.
- **Fine-tuning:** "model development and training" is out of scope, but *deploying and lifecycle-managing* fine-tuned/LoRA models on SageMaker AI is in scope (1.2.4).
