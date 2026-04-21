import { z } from 'zod';

// ---------------------------------------------------------------------------
// Allowed MIME types for document upload
// ---------------------------------------------------------------------------
const ALLOWED_TYPES = new Set([
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'text/plain',
  'image/jpeg',
  'image/png',
  'image/gif',
  'image/webp',
  'audio/mpeg',
  'audio/wav',
  'audio/mp4',
  'audio/ogg',
]);

const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50 MB

// ---------------------------------------------------------------------------
// Document upload schema
// ---------------------------------------------------------------------------
export const uploadDocumentSchema = z.object({
  file: z
    .instanceof(File, { message: 'A file is required' })
    .refine((f) => f.size > 0, { message: 'File must not be empty' })
    .refine((f) => f.size <= MAX_FILE_SIZE_BYTES, {
      message: 'File exceeds the 50 MB size limit',
    })
    .refine((f) => ALLOWED_TYPES.has(f.type), {
      message: 'Unsupported file type. Allowed: PDF, DOCX, TXT, images, audio',
    }),
  title: z
    .string()
    .min(1, 'Title is required')
    .max(255, 'Title must be 255 characters or fewer')
    .optional(),
});

export type UploadDocumentInput = z.infer<typeof uploadDocumentSchema>;

// ---------------------------------------------------------------------------
// Chat / query message schema
// ---------------------------------------------------------------------------
export const querySchema = z.object({
  question: z
    .string()
    .min(1, 'Message cannot be empty')
    .max(1000, 'Message must be 1000 characters or fewer')
    .refine((s) => s.trim().length > 0, { message: 'Message cannot be blank' }),
});

export type QueryInput = z.infer<typeof querySchema>;

// ---------------------------------------------------------------------------
// Flashcard schema (for manual creation)
// ---------------------------------------------------------------------------
export const flashcardSchema = z.object({
  question: z
    .string()
    .min(1, 'Question is required')
    .max(500, 'Question must be 500 characters or fewer'),
  answer: z
    .string()
    .min(1, 'Answer is required')
    .max(2000, 'Answer must be 2000 characters or fewer'),
});

export type FlashcardInput = z.infer<typeof flashcardSchema>;
