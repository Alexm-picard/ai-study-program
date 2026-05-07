import axios, { type AxiosInstance } from 'axios';
import type {
  Document,
  UploadResponse,
  QueryRequest,
  QueryResponse,
  Flashcard,
  ReviewRequest,
  ReviewResponse,
  DriveFileList,
  ImportFileResponse,
  ChatSession,
  ChatSessionDetail,
  ChatMessage,
  UserPreferences,
  StudyPack,
  EditorDoc,
  EditorDocSummary,
  CoachTurn,
  CoachResponse,
  GapReport,
  DifficultyLevel,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// Convert snake_case keys to camelCase recursively
function toCamelCase(s: string): string {
  return s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());
}
function transformKeys(val: unknown): unknown {
  if (Array.isArray(val)) return val.map(transformKeys);
  if (val !== null && typeof val === 'object') {
    return Object.fromEntries(
      Object.entries(val as Record<string, unknown>).map(([k, v]) => [
        toCamelCase(k),
        transformKeys(v),
      ]),
    );
  }
  return val;
}

class ApiClient {
  private client: AxiosInstance;
  private tokenGetter: (() => Promise<string | null>) | null = null;

  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      headers: { 'Content-Type': 'application/json' },
    });

    // Attach Clerk JWT before every request
    this.client.interceptors.request.use(async (config) => {
      if (this.tokenGetter) {
        const token = await this.tokenGetter();
        if (token) config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    });

    // Convert snake_case response keys to camelCase
    this.client.interceptors.response.use((response) => {
      response.data = transformKeys(response.data);
      return response;
    });
  }

  /** Called once from AuthContext after Clerk loads. */
  setTokenGetter(fn: () => Promise<string | null>) {
    this.tokenGetter = fn;
  }

  // Document endpoints
  async uploadDocument(file: File, title: string): Promise<UploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('title', title);
    const response = await this.client.post('/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  }

  async getDocuments(
    page = 1,
    pageSize = 20,
    search?: string,
    options?: { signal?: AbortSignal },
  ): Promise<{ documents: Document[]; total: number }> {
    const response = await this.client.get('/documents', {
      params: { page, page_size: pageSize, ...(search ? { search } : {}) },
      signal: options?.signal,
    });
    return response.data;
  }

  async getDocumentStatus(documentId: string): Promise<Document> {
    const response = await this.client.get(`/documents/${documentId}/status`);
    return response.data;
  }

  async deleteDocument(documentId: string): Promise<void> {
    await this.client.delete(`/documents/${documentId}`);
  }

  async reprocessDocument(documentId: string): Promise<{ message: string }> {
    const response = await this.client.post(`/documents/${documentId}/reprocess`);
    return response.data;
  }

  async getDocumentDownloadUrl(
    documentId: string,
  ): Promise<{ signedUrl: string; fileType: string }> {
    const response = await this.client.get(`/documents/${documentId}/download-url`);
    return response.data;
  }

  async getDocumentPreview(documentId: string): Promise<{
    status: string;
    previewType: string | null;
    preview: { type: string; content: unknown } | null;
  }> {
    const response = await this.client.get(`/documents/${documentId}/preview`);
    return response.data;
  }

  async getDocumentChunks(documentId: string): Promise<{
    documentId: string;
    documentTitle: string;
    chunks: { chunkId: string; content: string; chunkIndex: number }[];
  }> {
    const response = await this.client.get(`/documents/${documentId}/chunks`);
    return response.data;
  }

  // Study endpoints
  async query(data: QueryRequest): Promise<QueryResponse> {
    const response = await this.client.post('/study/query', data);
    return response.data;
  }

  // Flashcard endpoints — all live under /study prefix
  async getDueFlashcards(limit = 20, options?: { signal?: AbortSignal }): Promise<Flashcard[]> {
    const response = await this.client.get('/study/flashcards/due', {
      params: { limit },
      signal: options?.signal,
    });
    // Backend returns { cards: [...], total: N }
    return response.data.cards ?? response.data;
  }

  async reviewFlashcard(cardId: string, data: ReviewRequest): Promise<ReviewResponse> {
    const response = await this.client.post('/study/flashcards/review', {
      card_id: cardId,
      quality_rating: data.quality,
      response_time: data.responseTime,
    });
    return response.data;
  }

  async createFlashcard(
    question: string,
    answer: string,
    sourceChunkId?: string,
  ): Promise<Flashcard> {
    const response = await this.client.post('/study/flashcards/create', {
      question,
      answer,
      source_chunk_id: sourceChunkId,
    });
    return response.data;
  }

  // Google Drive endpoints
  async getGoogleDriveAuthUrl(): Promise<{ authorizationUrl: string }> {
    const response = await this.client.get('/integrations/google-drive/authorize');
    return response.data;
  }

  async checkDriveConnected(): Promise<{ connected: boolean }> {
    const response = await this.client.get('/integrations/google-drive/status');
    return response.data;
  }

  async disconnectDrive(): Promise<{ disconnected: boolean }> {
    const response = await this.client.delete('/integrations/google-drive/disconnect');
    return response.data;
  }

  async getDriveThumbnail(driveFileId: string): Promise<{ thumbnailLink: string | null }> {
    const response = await this.client.get(
      `/integrations/google-drive/files/${driveFileId}/thumbnail`,
    );
    return response.data;
  }

  async listGoogleDriveFiles(folderId?: string): Promise<DriveFileList> {
    const response = await this.client.get('/integrations/google-drive/files', {
      params: { folder_id: folderId },
    });
    return response.data;
  }

  async importGoogleDriveFile(fileId: string): Promise<ImportFileResponse> {
    const response = await this.client.post('/integrations/google-drive/import', {
      drive_file_id: fileId,
    });
    return response.data;
  }

  // Chat endpoints
  async createChatSession(data: {
    tutoringMode?: string;
    documentId?: string;
    title?: string;
  }): Promise<ChatSession> {
    const response = await this.client.post('/study/chat/sessions', {
      tutoring_mode: data.tutoringMode,
      document_id: data.documentId,
      title: data.title,
    });
    return response.data;
  }

  async listChatSessions(): Promise<ChatSession[]> {
    const response = await this.client.get('/study/chat/sessions');
    return response.data;
  }

  async getChatSession(sessionId: string): Promise<ChatSessionDetail> {
    const response = await this.client.get(`/study/chat/sessions/${sessionId}`);
    return response.data;
  }

  async sendChatMessage(sessionId: string, content: string): Promise<ChatMessage> {
    const response = await this.client.post(`/study/chat/sessions/${sessionId}/messages`, {
      content,
    });
    return response.data;
  }

  async deleteChatSession(sessionId: string): Promise<void> {
    await this.client.delete(`/study/chat/sessions/${sessionId}`);
  }

  // User preferences endpoints
  async getPreferences(): Promise<UserPreferences> {
    const response = await this.client.get('/user/preferences');
    return response.data;
  }

  async updatePreferences(data: Partial<UserPreferences>): Promise<UserPreferences> {
    const response = await this.client.patch('/user/preferences', {
      daily_flashcards_goal: data.dailyFlashcardsGoal,
      daily_study_minutes_goal: data.dailyStudyMinutesGoal,
      daily_documents_goal: data.dailyDocumentsGoal,
      notifications_enabled: data.notificationsEnabled,
    });
    return response.data;
  }

  async createSupportTicket(
    title: string,
    description: string,
  ): Promise<{
    issueNumber: number;
    issueUrl: string;
    message: string;
  }> {
    const response = await this.client.post('/support/ticket', { title, description });
    return response.data;
  }

  // Study Pack endpoints
  async getStudyPacks(): Promise<StudyPack[]> {
    const response = await this.client.get('/study-packs/');
    return response.data;
  }

  async createStudyPack(data: { name: string; description?: string }): Promise<StudyPack> {
    const response = await this.client.post('/study-packs/', data);
    return response.data;
  }

  async joinStudyPack(inviteCode: string): Promise<StudyPack> {
    const response = await this.client.post('/study-packs/join', { invite_code: inviteCode });
    return response.data;
  }

  async getStudyPack(packId: string): Promise<StudyPack> {
    const response = await this.client.get(`/study-packs/${packId}`);
    return response.data;
  }

  async leaveStudyPack(packId: string): Promise<void> {
    await this.client.post(`/study-packs/${packId}/leave`);
  }

  async deleteStudyPack(packId: string): Promise<void> {
    await this.client.delete(`/study-packs/${packId}`);
  }

  async refreshPackStreak(packId: string): Promise<StudyPack> {
    const response = await this.client.post(`/study-packs/${packId}/refresh-streak`);
    return response.data;
  }

  // StudyDocs — editor document endpoints
  async listEditorDocs(): Promise<EditorDocSummary[]> {
    const response = await this.client.get('/editor-docs/');
    return response.data;
  }

  async createEditorDoc(title?: string): Promise<EditorDoc> {
    const response = await this.client.post('/editor-docs/', { title: title ?? 'Untitled' });
    return response.data;
  }

  async getEditorDoc(docId: string): Promise<EditorDoc> {
    const response = await this.client.get(`/editor-docs/${docId}`);
    return response.data;
  }

  async saveEditorDoc(
    docId: string,
    patch: {
      title?: string;
      contentJson?: Record<string, unknown>;
      contentText?: string;
      wordCount?: number;
    },
  ): Promise<EditorDoc> {
    // The response interceptor only transforms responses, not request bodies.
    // Manually map camelCase fields to snake_case for the backend.
    const body: Record<string, unknown> = {};
    if (patch.title !== undefined) body.title = patch.title;
    if (patch.contentJson !== undefined) body.content_json = patch.contentJson;
    if (patch.contentText !== undefined) body.content_text = patch.contentText;
    if (patch.wordCount !== undefined) body.word_count = patch.wordCount;
    const response = await this.client.patch(`/editor-docs/${docId}`, body);
    return response.data;
  }

  async deleteEditorDoc(docId: string): Promise<void> {
    await this.client.delete(`/editor-docs/${docId}`);
  }

  async sendCoachMessage(
    docId: string,
    body: { message: string; selection?: string; conversationHistory?: CoachTurn[] },
  ): Promise<CoachResponse> {
    const payload: Record<string, unknown> = { message: body.message };
    if (body.selection) payload.selection = body.selection;
    if (body.conversationHistory) payload.conversation_history = body.conversationHistory;
    const response = await this.client.post(`/editor-docs/${docId}/coach`, payload);
    return response.data;
  }

  /**
   * Stream coach tokens via the /coach/stream endpoint.
   * Calls onToken for each arriving token string, onDone when complete.
   * Returns an AbortController so the caller can cancel mid-stream.
   */
  streamCoachMessage(
    docId: string,
    body: { message: string; selection?: string; conversationHistory?: CoachTurn[] },
    onToken: (token: string) => void,
    onDone: () => void,
    onError: (msg: string) => void,
  ): AbortController {
    const ctrl = new AbortController();

    const payload: Record<string, unknown> = { message: body.message };
    if (body.selection) payload.selection = body.selection;
    if (body.conversationHistory) payload.conversation_history = body.conversationHistory;

    (async () => {
      try {
        // Grab the Clerk token the same way the axios interceptor does
        const token = this.tokenGetter ? await this.tokenGetter() : null;
        const headers: Record<string, string> = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const res = await fetch(`${API_BASE_URL}/editor-docs/${docId}/coach/stream`, {
          method: 'POST',
          headers,
          body: JSON.stringify(payload),
          signal: ctrl.signal,
        });

        if (!res.ok || !res.body) {
          onError('Coach unavailable');
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buf = '';

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const lines = buf.split('\n');
          buf = lines.pop() ?? '';
          for (const line of lines) {
            if (!line.trim()) continue;
            try {
              const chunk = JSON.parse(line) as { token?: string; done?: boolean; error?: string };
              if (chunk.error) {
                onError(chunk.error);
                return;
              }
              if (chunk.done) {
                onDone();
                return;
              }
              if (chunk.token) onToken(chunk.token);
            } catch {
              /* ignore malformed lines */
            }
          }
        }
        onDone();
      } catch (err: unknown) {
        if ((err as { name?: string }).name !== 'AbortError') onError('Connection lost');
      }
    })();

    return ctrl;
  }

  async inviteCollaborator(
    docId: string,
    email: string,
    permission: 'viewer' | 'editor',
  ): Promise<EditorDoc> {
    const response = await this.client.post(`/editor-docs/${docId}/invite`, { email, permission });
    return response.data;
  }

  async removeCollaborator(docId: string, collaboratorUserId: string): Promise<void> {
    await this.client.delete(`/editor-docs/${docId}/collaborators/${collaboratorUserId}`);
  }

  async updateCollaboratorPermission(
    docId: string,
    collaboratorUserId: string,
    permission: 'viewer' | 'editor',
  ): Promise<EditorDoc> {
    const response = await this.client.patch(
      `/editor-docs/${docId}/collaborators/${collaboratorUserId}`,
      { permission },
    );
    return response.data;
  }

  async generateShareLink(docId: string): Promise<{ shareToken: string; docId: string }> {
    const response = await this.client.post(`/editor-docs/${docId}/share-link`);
    return response.data;
  }

  async revokeShareLink(docId: string): Promise<void> {
    await this.client.delete(`/editor-docs/${docId}/share-link`);
  }

  async getDocByShareToken(shareToken: string): Promise<EditorDoc> {
    const response = await this.client.get(`/editor-docs/by-token/${shareToken}`);
    return response.data;
  }

  // Returns the WebSocket *base* URL for real-time collab. y-websocket's
  // WebsocketProvider appends `/${roomName}` and the params query string itself,
  // so we must NOT include the docId or token in this URL — passing them here
  // produces `wss://.../collab/<id>?token=.../<id>` which is malformed.
  getCollabWsBaseUrl(): string {
    const base = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(
      /^http/,
      'ws',
    );
    return `${base}/collab`;
  }

  // Knowledge gap detection
  async getGapReport(): Promise<GapReport> {
    const response = await this.client.get('/study/gaps');
    return response.data;
  }

  // Adaptive difficulty level
  async getDifficultyLevel(): Promise<DifficultyLevel> {
    const response = await this.client.get('/study/difficulty');
    return response.data;
  }

  /** Generic GET — exposes the authenticated axios instance for ad-hoc requests. */
  get<T = unknown>(
    url: string,
    config?: Parameters<AxiosInstance['get']>[1],
  ): Promise<{ data: T }> {
    return this.client.get<T>(url, config);
  }
}

export const api = new ApiClient();
