# VoiceNest — RAG Integration Plan

## 1. Project Objective

Develop an AI-powered customer service system for VoiceNest in which AI agents handle customer calls using:

- **Retrieval-Augmented Generation (RAG):** To answer questions using approved business knowledge.
- **Real-Time APIs:** To retrieve current, customer-specific information, such as order status and delivery updates.
- **Existing VoiceNest Call Infrastructure:** To deliver responses through the existing AI voice agent and SIP call service.

The objective is to provide accurate, context-aware, and reliable customer support through AI-powered voice conversations.

---

## 2. Proposed System Scope

The system will work with two primary information sources.

### A. Business Knowledge Base

RAG will provide information such as:

- Business policies and procedures.
- Frequently asked questions (FAQs).
- Product and service information.
- Delivery, return, and refund policies.
- General business information.
- Verified operational knowledge extracted from production applications such as BILI.
- Relevant information from other services operating in this industry.

### B. Real-Time Customer Information

Secure API endpoints will provide information that changes over time, including:

- Order status.
- Delivery and tracking information.
- Customer-specific service updates.
- Other information available from authorized business systems.

RAG will not be treated as the source of truth for changing customer-specific information.

---

## 3. Implementation Roadmap

### Phase 1 — Repository Setup and Understanding

**Objective:** Run and understand the supervisor-provided RAG repository before making modifications or integrating it with VoiceNest.

**Tasks:**

1. Review the repository structure, README, requirements, and sample data.
2. Understand the responsibilities of:
   - `create_database.py`
   - `query_data.py`
   - `compare_embeddings.py`
   - `inspect_chroma.py`
3. Create an isolated Python virtual environment for the RAG repository.
4. Install dependencies and identify compatibility issues.
5. Run the documented database creation and document ingestion process.
6. Execute the sample query and verify the returned results.
7. Understand the complete workflow:

   Document → Text Extraction → Chunking → Embeddings → ChromaDB → Retrieval → LLM Response

8. Identify the existing embedding model, LLM, vector database configuration, and API-key requirements.
9. Document working commands, errors, limitations, and unresolved questions.

**Deliverables:**
- Successfully running sample RAG application.
- Repository workflow documentation.
- Dependency and compatibility report.
- Identified models and configuration.

**Completion Criteria:**
- The sample application runs successfully.
- A sample query returns relevant information grounded in the source documents.
- The existing architecture and workflow are understood.

**Restrictions:**
- No VoiceNest integration during this phase.
- Do not modify VoiceNest's virtual environment.
- Do not select or replace major technologies without evaluation and discussion.
- Do not introduce real customer data.

---

### Phase 2 — RAG Architecture Assessment and Performance Benchmarking

**Objective:** Evaluate the existing RAG implementation, identify its limitations, and measure its performance before deciding how it should be adapted for VoiceNest.

**Tasks:**

1. Review document ingestion and extraction.
2. Evaluate chunking and metadata handling.
3. Review embedding generation and vector storage.
4. Evaluate retrieval relevance and answer quality.
5. Review document updates and deletion mechanisms.
6. Identify limitations in the existing implementation.
7. Evaluate English and Bangla language support.
8. Compare suitable embedding and retrieval approaches based on quality, cost, and latency.

**Performance Benchmarking:**

9. Measure document retrieval latency separately from LLM response-generation latency.
10. Measure the total RAG response time, from receiving a question to generating the final answer.
11. Record performance across representative English, Bangla, and mixed-language questions.
12. Measure average, median (P50), and P95 response times where sufficient test samples are available.
13. Identify performance bottlenecks in retrieval, embedding generation, and LLM response generation.
14. Document the test environment, dataset size, model configuration, and measurement results.

**Deliverables:**
- RAG architecture assessment.
- Identified improvement requirements.
- Technology evaluation report.
- RAG performance benchmark report.
- Proposed architecture for approval.

**Completion Criteria:**
- Retrieval and LLM latency are measured separately.
- End-to-end RAG response latency is documented.
- English and Bangla retrieval quality is evaluated.
- Performance limitations and potential bottlenecks are identified.
- Proposed improvements are documented.

**Decision Gate:** Final technology choices and acceptable latency targets must be discussed and approved before implementation.

---

### Phase 3 — Business Knowledge Base Preparation

**Objective:** Prepare a reliable and maintainable knowledge base containing approved business information.

**Tasks:**

1. Identify available business knowledge sources.
2. Collect approved policies, FAQs, product information, and service documentation.
3. Identify relevant operational knowledge from production applications such as BILI.
4. Define document ingestion and update procedures.
5. Establish source ownership and information freshness requirements.
6. Define access permissions and data privacy rules.
7. Separate general business knowledge from private customer-specific information.

**Deliverables:**
- Business knowledge source inventory.
- Knowledge base structure.
- Document preparation and update workflow.
- Data access and privacy requirements.

---

### Phase 4 — RAG Integration with the VoiceNest AI Agent

**Objective:** Connect the RAG retrieval workflow to the existing VoiceNest AI agent.

**Tasks:**

1. Define a modular interface between the AI agent and RAG service.
2. Send relevant customer questions to the retrieval system.
3. Retrieve relevant business information.
4. Provide retrieved context to the AI agent.
5. Generate responses grounded in retrieved information.
6. Handle missing, outdated, or conflicting information.
7. Prevent unsupported answers when reliable information is unavailable.

**Deliverables:**
- RAG-to-agent integration.
- Context retrieval workflow.
- Source-grounded response handling.
- Missing-information handling.

---

### Phase 5 — Real-Time Customer API Integration

**Objective:** Enable the AI agent to retrieve current customer-specific information from authorized business systems.

**Tasks:**

1. Identify the authoritative system for customer and order information.
2. Confirm API availability and access permissions.
3. Define the required API endpoints and response structure.
4. Implement secure authentication and authorization.
5. Retrieve current order and delivery information.
6. Add timeout, validation, and error handling.
7. Ensure customer information is only accessible to authorized requests.

**Deliverables:**
- Approved API integration design.
- Secure customer-information retrieval workflow.
- API error and access-control handling.

**Dependency:** Implementation requires confirmation of the authoritative business system and API access.

---

### Phase 6 — Customer Question Routing

**Objective:** Determine whether a customer question requires business knowledge retrieval or real-time information.

**Tasks:**

1. Identify general business questions.
2. Route business questions to RAG.
3. Identify customer-specific and order-related questions.
4. Route those questions to the relevant API.
5. Request clarification when required information is missing.
6. Combine retrieved business context and API results when necessary.
7. Handle unavailable information safely.

**Deliverables:**
- Question classification and routing workflow.
- RAG and API coordination.
- Clarification and fallback handling.

---

### Phase 7 — VoiceNest Call Service Integration

**Objective:** Integrate the completed knowledge and API workflows into the existing VoiceNest AI voice service.

**Tasks:**

1. Connect the RAG-enabled agent to the existing call-processing architecture.
2. Support SIP-based customer conversations.
3. Preserve existing browser-based voice functionality.
4. Maintain multi-turn conversations.
5. Support interruption handling.
6. Ensure the AI agent can retrieve information during an active call.
7. Maintain operational logging without storing private conversation content unnecessarily.

**Deliverables:**
- RAG-enabled VoiceNest voice agent.
- SIP call integration.
- Preserved browser-based functionality.
- Multi-turn customer conversation support.

---

### Phase 8 — Testing, Validation and End-to-End Performance Benchmarking

**Objective:** Verify the complete system's accuracy, reliability, and response speed under realistic customer-call conditions.

**Functional Testing:**

1. Test document ingestion and retrieval accuracy.
2. Test English and Bangla question handling.
3. Test mixed-language customer questions.
4. Test business policy and FAQ responses.
5. Test missing, outdated, or conflicting knowledge.
6. Test real-time order information retrieval.
7. Test API authentication and authorization.
8. Test API timeout and failure scenarios.
9. Test multi-turn voice conversations.
10. Test SIP and browser functionality.
11. Test interruption handling.

**Voice Performance Benchmarking:**

12. Measure retrieval latency during active voice conversations.
13. Measure LLM response-generation latency.
14. Measure total time from the customer's completed question to the AI's first audible response.
15. Measure the complete response-generation time where applicable.
16. Record average, median (P50), and P95 latency across representative test calls.
17. Compare performance across SIP and browser-based voice sessions.
18. Identify delays caused by retrieval, LLM processing, audio processing, or network communication.
19. Evaluate performance under different question types and multi-turn conversations.
20. Compare the results against the Phase 2 baseline and approved latency targets.

**Deliverables:**
- Functional test cases and results.
- Retrieval and response latency benchmark.
- SIP and browser performance comparison.
- Identified issues and fixes.
- Integration validation report.
- Production-readiness assessment.

**Completion Criteria:**
- RAG returns relevant business information.
- Real-time APIs return authorized and current customer information.
- English, Bangla, and mixed-language interactions work as expected.
- SIP and browser-based conversations remain functional.
- Multi-turn conversations and interruptions work reliably.
- End-to-end voice response latency is measured and assessed against approved targets.
- Critical performance and reliability issues are resolved or documented.

---

## 4. Security and Data Handling Requirements

- Never expose API keys or credentials in frontend code.
- Never commit secrets to Git.
- Keep private customer information separate from general business knowledge.
- Apply authentication and authorization to customer-specific API requests.
- Use only approved business information in the knowledge base.
- Avoid storing call recordings, transcripts, or sensitive customer information unless explicitly required and authorized.
- Maintain operational logs for monitoring and troubleshooting.

---

## 5. Development Rules

1. Understand the supervisor-provided RAG repository before adapting it.
2. Keep the RAG repository separate from VoiceNest during Phase 1.
3. Do not modify or push changes to the supervisor's repository without explicit authorization.
4. Preserve existing VoiceNest browser and SIP functionality.
5. Avoid unnecessary changes to existing code.
6. Make changes incrementally and document significant modifications.
7. Discuss major technology decisions before implementation.
8. Validate each phase before moving to the next phase.

---

## 6. Expected Final Outcome

A production-ready VoiceNest AI customer-service system capable of:

- Answering business-related questions using an approved RAG knowledge base.
- Retrieving current customer-specific information through secure APIs.
- Supporting English and Bangla customer interactions.
- Handling multi-turn conversations through the existing voice infrastructure.
- Providing reliable, context-aware, and business-grounded responses.
- Delivering responsive voice interactions with measured and validated end-to-end latency.