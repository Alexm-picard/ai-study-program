# AI Study Platform - Frontend

React + TypeScript frontend for the AI Study Platform.

## Features

- **Authentication**: Login and registration with JWT tokens
- **Document Upload**: Drag-and-drop file upload with progress tracking
- **Study Sessions**: Ask questions with multiple tutoring modes
- **Flashcard Review**: Spaced repetition with SM-2 algorithm
- **Google Drive Integration**: Import files directly from Google Drive

## Tech Stack

- React 18
- TypeScript
- Vite
- React Router
- Axios
- Tailwind CSS

## Getting Started

### Prerequisites

- Node.js 18+ and npm
- Backend API running on http://localhost:8000

### Installation

```bash
npm install
```

### Development

```bash
npm run dev
```

The app will be available at http://localhost:5173

### Build

```bash
npm run build
```

### Preview Production Build

```bash
npm run preview
```

## Environment Variables

Create a `.env` file based on `.env.example`:

```
VITE_API_BASE_URL=http://localhost:8000
```

## Project Structure

```
src/
├── components/       # Reusable components
│   ├── Layout.tsx
│   └── ProtectedRoute.tsx
├── contexts/         # React contexts
│   └── AuthContext.tsx
├── lib/              # Utilities and API client
│   └── api.ts
├── pages/            # Page components
│   ├── Home.tsx
│   ├── Login.tsx
│   ├── Register.tsx
│   ├── Documents.tsx
│   ├── Study.tsx
│   ├── Flashcards.tsx
│   └── GoogleDrive.tsx
├── types/            # TypeScript types
│   └── index.ts
├── App.tsx           # Main app component
└── main.tsx          # Entry point
```

## Features Overview

### Authentication
- JWT-based authentication with automatic token refresh
- Protected routes that redirect to login
- Logout functionality

### Document Management
- Upload documents (PDF, PNG, JPG, MP3, WAV, TXT, DOCX)
- View processing status
- Delete documents
- Storage quota display

### Study Sessions
- Multiple tutoring modes:
  - Direct Explanation
  - Socratic Questioning
  - Active Recall
  - Flashcard Generation
- Source citations
- Follow-up questions
- Generate and save flashcards

### Flashcard Review
- Spaced repetition scheduling
- Quality ratings (0-5)
- Progress tracking
- Response time tracking

### Google Drive Integration
- OAuth 2.0 authentication
- Browse Drive files
- Import files to platform
