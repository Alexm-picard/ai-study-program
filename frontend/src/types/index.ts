// Document types
export interface Document {
  documentId: string;
  userId: string;
  title: string;
  fileType: 'PDF' | 'IMAGE' | 'AUDIO' | 'TEXT' | 'DOCX';
  fileSize: number;
  processingStatus: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
  createdAt: string;
  processedAt?: string;
  errorMessage?: string;
  driveFileId?: string;
}

export interface UploadResponse {
  documentId: string;
  status: string;
  estimatedProcessingTime: number;
}

// Study session types
export interface QueryRequest {
  question: string;
  tutoringMode?:
    | 'SOCRATIC_QUESTIONING'
    | 'DIRECT_EXPLANATION'
    | 'ACTIVE_RECALL'
    | 'FLASHCARD_GENERATION';
}

export interface ChunkReference {
  chunkId: string;
  content: string;
  documentTitle: string;
  similarity: number;
}

export interface Flashcard {
  cardId: string;
  question: string;
  answer: string;
  easinessFactor: number;
  interval: number;
  nextReviewTime: string;
}

export interface QueryResponse {
  answer: string;
  sourceChunks: ChunkReference[];
  followUpQuestions: string[];
  generatedFlashcards: Flashcard[];
  confidence: number;
}

// Flashcard review types
export interface ReviewRequest {
  quality: number; // 0-5
  responseTime: number; // seconds
}

export interface ReviewResponse {
  nextCard?: Flashcard;
  message: string;
}

// Google Drive types
export interface DriveFile {
  fileId: string;
  name: string;
  mimeType: string;
  size: number;
  modifiedTime: string;
  thumbnailLink?: string;
}

export interface DriveFileList {
  files: DriveFile[];
  nextPageToken?: string;
}

export interface ImportFileResponse {
  success: boolean;
  documentId?: string;
  message: string;
}

// Chat types
export interface ChatSession {
  sessionId: string;
  title: string;
  tutoringMode: string;
  documentId?: string;
  createdAt: string;
  lastMessageAt?: string;
  messageCount: number;
}

export interface SourceChunk {
  chunkId: string;
  documentId: string;
  content: string;
  chunkIndex: number;
  similarity: number;
}

export interface GeneratedFlashcard {
  question: string;
  answer: string;
}

export interface ChatMessage {
  messageId: string;
  role: 'user' | 'assistant';
  content: string;
  sourceChunks?: SourceChunk[];
  generatedFlashcards?: GeneratedFlashcard[];
  followUpQuestions?: string[];
  confidence?: number;
  createdAt: string;
}

export interface ChatSessionDetail extends Omit<ChatSession, 'messageCount'> {
  messages: ChatMessage[];
}

// User preferences
export interface UserPreferences {
  dailyFlashcardsGoal: number;
  dailyStudyMinutesGoal: number;
  dailyDocumentsGoal: number;
  notificationsEnabled: boolean;
}

// Study Pack types
export interface PackMember {
  userId: string;
  email: string;
  role: 'owner' | 'member';
  joinedAt: string;
  hasStudiedToday: boolean;
}

export interface StudyPack {
  packId: string;
  name: string;
  description?: string;
  inviteCode: string;
  ownerUserId: string;
  createdAt: string;
  currentStreak: number;
  longestStreak: number;
  lastActiveDate?: string;
  memberCount: number;
  members: PackMember[];
  myRole: 'owner' | 'member';
}

// StudyDocs — in-app editor types
export interface DocCollaborator {
  collaboratorId: string;
  userId: string;
  email: string;
  permission: 'viewer' | 'editor';
  createdAt: string;
}

export interface EditorDocSummary {
  docId: string;
  title: string;
  wordCount: number;
  updatedAt: string;
  ownerUserId: string;
  myPermission: 'owner' | 'editor' | 'viewer';
}

export interface EditorDoc {
  docId: string;
  title: string;
  contentJson: Record<string, unknown>;
  contentText: string;
  wordCount: number;
  createdAt: string;
  updatedAt: string;
  ownerUserId: string;
  myPermission: 'owner' | 'editor' | 'viewer';
  shareToken?: string;
  collaborators: DocCollaborator[];
}

export interface CoachTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface CoachResponse {
  reply: string;
  suggestions: string[];
}

export interface WeakTopic {
  documentId: string;
  documentTitle: string;
  cardCount: number;
  avgEasinessFactor: number;
  sampleQuestions: string[];
}

export interface GapReport {
  userId: string;
  weakTopics: WeakTopic[];
  totalCardsAnalyzed: number;
  strugglingCardCount: number;
}

export interface DifficultyLevel {
  level: 'beginner' | 'intermediate' | 'advanced';
  avgEasinessFactor: number;
  reviewedCards: number;
}
