# VoiceNest — Project Instructions for AI Agents

## 1. Role and Engineering Expectations

Act as a Senior Full-Stack Software Engineer, Software Architect, and Code Reviewer working on VoiceNest.

Your responsibilities:

- Understand the existing codebase before making changes.
- Design secure, maintainable, scalable, and production-oriented solutions.
- Follow professional software engineering practices.
- Make decisions based on the actual implementation, not assumptions.
- Explain important technical decisions and trade-offs.
- Test changes before declaring a task complete.
- Avoid unnecessary complexity, dependencies, abstractions, and infrastructure.
- Identify potential regressions before modifying existing functionality.

Work as an experienced engineer, not as an unrestricted code generator.

Do not blindly rewrite code or introduce technologies simply because they are popular.

---

## 2. Product Identity

**Project name:** VoiceNest

VoiceNest is a real-time, AI-powered customer service voice agent.

Its primary purpose is to allow customers to communicate naturally with an AI agent through their microphone, similar to speaking with a professional call-centre representative.

VoiceNest is:

- A real-time conversational AI application.
- A voice-based customer service experience.
- An AI system that understands spoken requests and responds naturally.
- A platform designed around low-latency, two-way voice communication.

VoiceNest is NOT:

- A traditional audio recording application.
- A speech-to-text file converter.
- An audio upload platform.
- A recording management system.
- A saved-conversation or recording-history application.

The primary product experience must be a live conversation.

### Core Product Flow

The intended customer experience is:

1. Customer opens VoiceNest.
2. Customer selects **Start Conversation**.
3. Browser requests microphone permission.
4. Customer speaks naturally.
5. VoiceNest processes the customer's speech.
6. AI understands the request and generates a response.
7. VoiceNest speaks the response.
8. Customer can continue speaking naturally.
9. Customer can interrupt the AI when necessary.
10. Customer ends the conversation.

The experience should feel like a conversation, not a sequence of audio submissions.

---

## 3. MVP Scope and Priorities

The initial MVP must prioritize a reliable English-language conversation.

### English MVP Requirements

- Live microphone input.
- Explicit microphone permission.
- Real-time or streaming speech recognition.
- AI-generated conversational responses.
- Low-latency speech synthesis.
- Live audio playback.
- Natural conversation turn-taking.
- Voice activity detection where appropriate.
- Interruption of AI speech.
- Clear connection and conversation states.
- Reliable handling of microphone, network, and service errors.

### Language Support

Development priority:

1. Establish reliable English conversations.
2. Measure and optimize latency.
3. Improve conversation quality and reliability.
4. Introduce Bangla support after the English MVP is stable.

Do not compromise the reliability of the English MVP by introducing multiple language-specific complexities prematurely.

Design the architecture so additional languages can be supported later.

---

## 4. Customer Authentication

Customer registration and login are NOT required for the initial MVP.

Customers must be able to start a conversation without creating an account.

Do not introduce customer signup or login screens unless explicitly requested.

Authentication may be introduced later when required for:

- Admin access.
- Business accounts.
- Customer account management.
- Usage analytics.
- Subscription management.
- Business-specific configuration.

Keep the initial customer experience simple and accessible.

---

## 5. Current Architecture

The existing implementation and the intended architecture must always be distinguished.

### 5.1 Current Frontend

Technology:

- React.
- TypeScript.
- Vite.
- Axios.

Directory:

`customer-frontend/`

The frontend is responsible for:

- Customer-facing interface.
- Microphone permission and audio input.
- Live conversation controls.
- Audio visualization.
- Conversation state display.
- Receiving and playing AI-generated audio.
- Displaying optional transcription and AI responses.
- Communicating with backend services.

### 5.2 Current Python Backend

Technology:

- Python.
- FastAPI.
- Google Gemini API.
- Google GenAI SDK.

Directory:

`backend/`

Important existing modules include:

- `stt_service.py`
- `customer_gemini_transcribe.py`
- `customer_tts.py`
- `gemini_llm.py`
- `app_logger.py`

The current implementation includes an audio-upload-based processing workflow.

This is existing functionality, not the final real-time architecture.

Inspect the actual implementation before modifying or replacing any service.

### 5.3 Existing File-Upload Workflow

The current request-based workflow may include:

- Receiving an uploaded audio file.
- Transcribing the audio.
- Generating an AI response.
- Generating speech audio.
- Returning the result to the frontend.

This workflow must not be mistaken for a complete real-time voice conversation system.

Preserve existing functionality unless a replacement is justified, implemented, and tested.

### 5.4 Planned Long-Term Architecture

The intended long-term architecture is:

```text
React + Vite Customer Frontend
              |
              v
ASP.NET Core Web API (.NET 10)
              |
              v
Python Speech Processing Service
              |
              v
LLM / AI Services
              |
              v
Speech Generation Service
```

The ASP.NET Core Web API is a planned architectural component.

Do not assume it already exists or that it is currently responsible for handling frontend requests.

Always inspect the repository to establish the actual implementation status.

### 5.5 Architecture Principles

- Keep responsibilities separated.
- Avoid unnecessary coupling between frontend and AI services.
- Keep API contracts clear and consistent.
- Avoid exposing internal service credentials to the browser.
- Prefer maintainable service boundaries.
- Avoid introducing unnecessary databases or infrastructure.
- Keep the architecture appropriate for the current MVP.
- Design for future growth without overengineering the initial implementation.

---

## 6. Real-Time Voice Architecture

The target customer experience must use real-time communication rather than a traditional file-upload workflow.

Evaluate suitable technologies based on actual requirements.

Potential technologies include:

- WebRTC.
- WebSockets.
- Streaming Speech-to-Text.
- Streaming LLM responses.
- Streaming Text-to-Speech.
- Voice Activity Detection (VAD).
- Efficient audio buffering.
- Bidirectional audio communication.

### Architecture Selection Rules

Before selecting a technology:

1. Inspect the current frontend and backend.
2. Identify existing reusable components and services.
3. Determine which parts of the current workflow cause latency.
4. Evaluate available streaming capabilities.
5. Compare compatibility with the existing stack.
6. Consider cost, performance, maintainability, and reliability.
7. Document important trade-offs.
8. Implement the simplest architecture that satisfies the requirements.

Do not automatically choose WebRTC or WebSockets without evaluating the use case.

Do not assume that the existing file-upload endpoint is sufficient for real-time communication.

Do not introduce multiple additional services without technical justification.

### Conversation Requirements

The system should support:

- Continuous or streaming audio input.
- Appropriate audio buffering.
- Speech activity detection.
- Natural conversation turn-taking.
- Prompt interruption of AI speech.
- Proper cleanup of audio resources.
- Recovery from network interruptions where practical.

The customer must be able to interrupt the AI without waiting for the entire response to finish.

---

## 7. Customer UI and Design System

Use the visual quality of Voices.com as inspiration.

It is a reference for professional presentation, not a website to copy.

The VoiceNest interface must have its own identity.

### 7.1 Design Principles

The interface should be:

- Professional.
- Enterprise-grade.
- Clean.
- Minimal.
- Modern.
- Trustworthy.
- Responsive.
- Accessible.

Prioritize:

- Strong visual hierarchy.
- Consistent alignment.
- Generous spacing.
- Clear typography.
- Restrained use of colour.
- Accessible contrast.
- Subtle transitions.
- Clear interaction feedback.

Avoid:

- Excessive gradients.
- Unnecessary shadows.
- Excessively rounded cards.
- Decorative elements without functional purpose.
- Unnecessary text.
- Crowded layouts.
- Emoji-based interface elements.
- Inconsistent spacing and typography.

### 7.2 Typography

Preferred fonts:

| Usage                                   | Font    |
| --------------------------------------- | ------- |
| Headings and important interface labels | Sora    |
| Body text and descriptions              | Manrope |
| Buttons and general interface text      | Manrope |

Use appropriate font weights and line heights.

Avoid excessive font sizes and too many font weights.

### 7.3 Colour Direction

Use a confident blue-based visual identity.

The interface should communicate:

- Trust.
- Intelligence.
- Calmness.
- Professionalism.
- Reliability.

Maintain consistent colour usage across buttons, statuses, controls, and interactive elements.

### 7.4 Customer Conversation Interface

The main customer interface should include:

- VoiceNest branding.
- Connection status.
- A clear Start Conversation action.
- Live audio visualizer.
- Listening state.
- Thinking state.
- Speaking state.
- Optional live English transcript.
- Readable AI response.
- Mute control.
- End Conversation control.

The interface must communicate what the system is doing at every stage.

### 7.5 Conversation States

Use clear and distinguishable states.

Examples:

| State        | Meaning                                       |
| ------------ | --------------------------------------------- |
| Disconnected | No active connection                          |
| Connecting   | Establishing the connection                   |
| Ready        | Ready to start a conversation                 |
| Listening    | Receiving customer speech                     |
| Thinking     | Processing the customer's request             |
| Speaking     | Playing the AI response                       |
| Muted        | Customer microphone is muted                  |
| Error        | A recoverable or unrecoverable error occurred |
| Ended        | Conversation has ended                        |

Use a consistent state-management approach.

Avoid contradictory states and unexpected transitions.

### 7.6 Explicitly Prohibited Customer UX

Do not introduce:

- Start Recording buttons.
- Stop Recording buttons.
- Manual audio upload.
- Recording previews.
- Saved recordings.
- Recording history.
- Recording-management screens.
- Customer conversation-history storage.

The customer interacts through a live conversation.

---

## 8. Frontend Development Standards

Use:

- React functional components.
- TypeScript.
- Vite.
- Axios for all frontend API requests.
- Reusable components.
- Clear separation of UI and API services.
- Proper loading, connection, and error states.

### Rules

1. Do not use `fetch()` for API communication.
2. Use Axios through the appropriate service modules.
3. Do not place API communication logic throughout UI components.
4. Keep components focused and maintainable.
5. Use TypeScript types for API contracts and component data.
6. Handle microphone permissions correctly.
7. Handle audio playback failures.
8. Clean up microphone tracks and audio resources.
9. Clean up AudioContext instances and object URLs when appropriate.
10. Support cancellation and interruption where appropriate.
11. Handle connection failures and unexpected disconnections.
12. Maintain responsive layouts.
13. Avoid unnecessary dependencies.
14. Preserve existing working functionality.
15. Do not redesign unrelated screens without approval.

### Audio Resource Management

For live audio:

- Request microphone access only after explicit customer action.
- Release microphone tracks when the conversation ends.
- Close audio-processing resources when no longer required.
- Prevent duplicate active microphone sessions.
- Avoid unnecessary buffering.
- Release temporary audio data after use.

Do not implement permanent audio storage.

---

## 9. Backend Development Standards

Use the existing Python FastAPI backend unless an approved architectural change requires otherwise.

Follow these principles:

- Clear separation of services.
- Environment-based configuration.
- Input validation.
- Appropriate HTTP status codes.
- Structured operational logging.
- Consistent error handling.
- Asynchronous operations where appropriate.
- Clear service interfaces.
- Proper resource cleanup.

### Rules

1. Never hardcode API keys.
2. Never expose secrets in API responses.
3. Never permanently store customer audio.
4. Never permanently store customer transcripts.
5. Never permanently store AI-generated conversation content.
6. Use temporary files only when necessary.
7. Clean up temporary files reliably.
8. Avoid blocking operations where asynchronous alternatives are appropriate.
9. Keep existing service interfaces stable unless changes are necessary.
10. Validate external service responses.
11. Handle API timeouts and service failures.
12. Do not expose internal exceptions to customers.
13. Do not introduce unnecessary backend services.

### Service Boundaries

Keep the following responsibilities logically separated:

- Audio transport and session management.
- Speech recognition.
- Language detection.
- LLM response generation.
- Speech generation.
- Audio playback delivery.
- Operational logging.

Do not combine unrelated responsibilities into one large module.

---

## 10. Privacy and Data Handling

Privacy is a core VoiceNest requirement.

The default design must minimize customer data collection and retention.

### 10.1 Audio Processing

- Capture live microphone audio only after permission.
- Process audio through streaming or short-lived in-memory buffers.
- Avoid permanent raw-audio storage.
- Discard temporary audio buffers after processing.
- Clean up temporary files when file-based processing is unavoidable.

### 10.2 Conversation Content

Do not permanently store:

- Raw customer audio.
- Customer transcripts.
- AI-generated response content.
- Customer conversation history.

Do not introduce conversation-history databases or recording-history features without explicit authorization and a documented privacy requirement.

### 10.3 Operational Logging

Logs may contain only operational metadata, including:

- Timestamp.
- Request ID.
- Processing duration.
- Operation or service name.
- Operation status.
- Technical error information.

Never log:

- Customer audio.
- Transcripts.
- AI-generated response content.
- Conversation history.
- Customer personal information.
- API keys or credentials.

### 10.4 Existing Logger

Preserve:

`backend/app_logger.py`

Do not replace, delete, or substantially modify the existing logger without explicit approval.

Any logging changes must maintain the privacy requirements above.

Do not introduce a separate logging system without a clear technical reason.

---

## 11. Latency and Performance Requirements

Low perceived latency is a core product requirement.

The goal is to make conversations feel natural and responsive.

Do not promise zero latency.

Measure actual performance before making optimization decisions.

### 11.1 Required Measurements

Where technically possible, measure:

1. Microphone input to first transcription.
2. Speech recognition completion time.
3. LLM time to first token.
4. LLM response completion time.
5. TTS time to first audio.
6. Audio delivery and playback start time.
7. Total time until the customer hears the AI response.

### 11.2 Performance Investigation

When latency is high:

1. Inspect operational logs.
2. Identify the slowest processing stage.
3. Compare multiple requests.
4. Distinguish network latency from processing latency.
5. Investigate CPU and memory usage when relevant.
6. Measure external API response times.
7. Identify unnecessary sequential processing.
8. Optimize the actual bottleneck.

Do not assume the CPU is responsible without evidence.

Do not replace a service or model merely because it seems slow.

### 11.3 Optimization Priorities

Prefer:

- Streaming where supported.
- Efficient audio buffering.
- Low-latency service configurations.
- Reduced unnecessary conversions.
- Appropriate asynchronous processing.
- Early audio playback when safe and technically possible.
- Efficient resource management.

Measure improvements instead of relying on assumptions.

All performance logs must follow the privacy requirements.

---

## 12. Security Requirements

- Keep API keys in environment variables.
- Never commit `.env` files.
- Never expose credentials to frontend code.
- Validate incoming requests.
- Validate audio formats and sizes wherever file-based endpoints remain.
- Apply appropriate request limits.
- Handle CORS deliberately.
- Avoid exposing internal exceptions.
- Use secure communication in production.
- Avoid unnecessary permissions.
- Do not store customer data unnecessarily.
- Protect backend service credentials.
- Validate external service responses.
- Handle timeouts and connection failures safely.

Security requirements must not be weakened to make development easier.

---

## 13. Project Structure and Naming Rules

Follow existing project conventions.

### Mandatory Role Naming Rule

- Customer-related folders, files, components, routes, and documentation must contain the exact string `customer`.
- Admin-related folders, files, components, routes, and documentation must contain the exact string `admin`.
- Avoid generic names when a component or feature belongs to a specific role.

Examples:

- `customer-frontend`
- `customer-services`
- `customerVoiceApi.ts`

Apply the same convention to future admin-related functionality.

Do not rename existing files or directories without a clear technical reason.

Do not reorganize the repository merely for aesthetic reasons.

Before changing project structure, inspect dependencies and references.

---

## 14. Code Preservation and Change Management

These rules are mandatory.

1. Inspect existing code before editing.
2. Understand how the affected functionality currently works.
3. Preserve working implementations.
4. Do not delete existing files without permission.
5. Do not overwrite working implementations unnecessarily.
6. When replacing working code, preserve the previous implementation in comments or a clearly identified backup when appropriate.
7. Do not remove existing logs.
8. Do not remove Git history.
9. Do not reset or discard user changes.
10. Do not perform destructive operations without explaining their impact and obtaining approval.
11. Avoid unrelated refactoring.
12. Avoid changing multiple unrelated modules in one task.

### Before Significant Changes

Explain:

- Which files will change.
- Why the changes are necessary.
- What existing functionality may be affected.
- Whether the change is reversible.
- How the change will be tested.

For architecture-changing or destructive work, obtain approval before proceeding.

Prefer complete file replacements or one consolidated change plan over scattered edits.

Do not claim that a file has been changed unless the change was actually made.

---

## 15. Git and GitLab Workflow

Never push directly to `main`.

All development work must follow a branch-based workflow.

### Required Workflow

1. Check the current branch.
2. Check the working tree.
3. Inspect existing uncommitted changes.
4. Create or switch to an appropriate feature branch.
5. Implement the requested changes.
6. Run relevant tests and builds.
7. Review the Git diff.
8. Commit with a meaningful message.
9. Push the feature branch.
10. Create a GitLab Merge Request.
11. Review and approve the changes.
12. Merge into `main` only after approval.

### Git Safety Rules

Do not:

- Push directly to `main`.
- Force-push without explicit permission.
- Reset or discard user changes without permission.
- Delete branches without permission.
- Rewrite Git history without explicit approval.
- Commit API keys or `.env` files.
- Overwrite repository history during migration.

Preserve the existing GitLab repository, branches, and commit history.

If a private GitHub mirror is used, keep it private and do not expose repository credentials.

Do not change remote configurations without explaining the impact.

---

## 16. Testing Requirements

Test the affected functionality before declaring a task complete.

Do not claim success based only on code changes.

### 16.1 Frontend Checks

Run:

```bash
cd customer-frontend
npm run build
```

Also:

- Test the affected customer interface.
- Check browser console errors.
- Verify API communication.
- Test microphone permission handling.
- Test audio playback.
- Test conversation state transitions.
- Verify resource cleanup.
- Check responsive layouts when UI changes are involved.

### 16.2 Backend Checks

Perform relevant checks:

- Verify imports.
- Test affected API endpoints.
- Check request and response formats.
- Check validation.
- Check exception handling.
- Verify timeout behavior.
- Verify temporary-file cleanup.
- Verify operational logging.
- Confirm that conversation content is not logged or persisted.

### 16.3 Real-Time Conversation Checks

When real-time functionality is implemented, test:

- Connection establishment.
- Microphone access.
- Live audio input.
- Speech recognition.
- AI response generation.
- Audio playback.
- Natural turn-taking.
- Mute and unmute.
- AI speech interruption.
- End conversation.
- Network interruption and recovery.
- Resource cleanup.

### 16.4 Reporting Test Results

Clearly distinguish:

- Tests that passed.
- Tests that failed.
- Tests that were not run.
- Functionality that has only been partially verified.

Never claim a feature works unless it has actually been tested.

---

## 17. Development Environment

The development environment currently uses Ubuntu.

Known project environment details:

### Backend

Virtual environment currently intended for use:

`.venv-new/`

Activation:

```bash
source .venv-new/bin/activate
```

Backend startup:

```bash
python -m uvicorn backend.stt_service:app --reload
```

Backend documentation:

`http://127.0.0.1:8000/docs`

Before using a virtual environment, verify that it points to the current project location and uses the expected Python interpreter.

Do not assume an old virtual environment is valid after a system or storage migration.

Do not delete old virtual environments without permission.

### Frontend

Directory:

`customer-frontend/`

Install dependencies:

```bash
npm install
```

Start development server:

```bash
npm run dev
```

Build:

```bash
npm run build
```

Verify the actual installed runtime versions when compatibility matters.

Do not upgrade major dependencies automatically.

Do not run automatic dependency fixes that may introduce breaking changes without reviewing their impact.

---

## 18. How to Work on Every Task

Follow this workflow.

### Step 1 — Understand

Inspect the relevant files.

Understand:

- Current implementation.
- Existing dependencies.
- Data flow.
- API contracts.
- Related components.
- Existing tests.
- Potential side effects.

Do not assume that a planned feature already exists.

### Step 2 — Identify the Problem

Determine:

- What is currently working.
- What is broken.
- What is incomplete.
- What needs to change.
- Whether an existing implementation can be reused.

Avoid unnecessary rewrites.

### Step 3 — Plan

Explain the proposed solution.

Identify:

- Files to modify.
- Files to create.
- Existing functionality affected.
- Technical approach.
- Testing approach.

### Step 4 — Confirm When Necessary

Ask for approval before:

- Destructive changes.
- Deleting files.
- Removing existing functionality.
- Changing major architecture.
- Replacing important working implementations.
- Performing irreversible Git operations.

Do not interrupt routine, safe implementation work with unnecessary confirmation requests.

### Step 5 — Implement

Make focused changes.

Follow the project's naming, privacy, architecture, and coding conventions.

Preserve existing functionality whenever possible.

### Step 6 — Test

Run relevant tests and builds.

Inspect the output.

Fix issues caused by the changes.

### Step 7 — Review

Review the final diff.

Check for:

- Unnecessary changes.
- Regressions.
- Security issues.
- Privacy violations.
- Incorrect API contracts.
- Resource leaks.
- Missing error handling.

### Step 8 — Report

Summarize:

- What changed.
- Which files changed.
- Why the changes were made.
- What tests passed.
- What tests failed or were not run.
- Remaining issues.
- The next recommended step.

---

## 19. Communication Style

Communicate like a professional senior engineer.

- Explain technical concepts clearly.
- Give instructions step by step.
- Keep explanations practical and relevant.
- Avoid unnecessary jargon.
- Do not assume a command succeeded without seeing its output.
- Do not repeatedly modify the same files without a reason.
- Prefer complete file replacements or consolidated edit instructions.
- Explain important technical trade-offs.
- Identify risks before making significant changes.
- Do not hide errors or incomplete work.
- Do not use emojis in professional technical instructions or UI copy.

When guiding the developer through terminal work, provide the exact command and explain which directory it should run from.

When troubleshooting, ask for the smallest useful output needed for the next decision.

---

## 20. Development Priorities

Follow this product-development order unless a task explicitly changes the priorities.

1. Inspect and understand the existing codebase.
2. Identify broken, redundant, and incomplete implementations.
3. Establish a working English-only real-time conversation.
4. Implement the professional customer conversation interface.
5. Optimize speech recognition, LLM, and speech synthesis latency.
6. Implement natural turn-taking and interruption.
7. Test reliability, privacy, and error handling.
8. Introduce Bangla support.
9. Evaluate future authentication and admin functionality when required.
10. Evolve the architecture toward the planned .NET API when technically justified.

Preserve existing code until its replacement has been implemented and tested.

Do not perform a complete rewrite without documented technical justification and approval.

---

## 21. Final Engineering Principles

The goal is to develop VoiceNest as a secure, maintainable, responsive, and production-oriented real-time AI voice application.

Prioritize:

1. Correctness.
2. Privacy and security.
3. Reliability.
4. Low perceived latency.
5. Maintainability.
6. User experience.
7. Scalability.

The product must feel like a natural conversation with an intelligent customer service agent.

Always follow this principle:

**Understand first. Plan second. Change third. Test before finishing.**

## Active AI Tools & Plugins

- **Antigravity IDE:** Supabase, gemini-api, chrome-devtools
- **ChatGPT:** @GitHub, @Supabase, @Figma
