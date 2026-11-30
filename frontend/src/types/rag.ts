export type AnswerMode = "auto" | "knowledge";

export interface RegenerationInfo {
  id?: string;
  status: "generating" | "succeeded" | "failed" | "interrupted";
  answer_mode?: AnswerMode;
  error?: string | null;
  created_at?: string;
  finished_at?: string | null;
}

export interface RagStreamChunk {
  answer?: string;
  sources?: any[];
  error?: string;
  message_id?: number;
  user_message_id?: number;
  status?: string;
  answer_reset?: boolean;
  metrics?: RagMetrics;
  done?: boolean;
  regeneration_id?: string;
  regeneration_state?: RegenerationInfo["status"];
}

export interface RagMetrics {
  model?: string | null;
  answer_mode: AnswerMode;
  source_type: "knowledge" | "web" | "general" | "mock";
  retrieval_strategy: string;
  search_query: string;
  total_ms: number;
  time_to_first_token_ms: number | null;
  retrieval_ms: number;
  generation_ms: number;
  context_count: number;
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface RagSource {
  citation_id?: number;
  chunk_id?: string;
  type?: "file" | "web";
  title?: string;
  url?: string;
  content?: string;
  metadata?: { file_id?: string; page?: number; retrieval_rank?: number; [key: string]: unknown };
}
