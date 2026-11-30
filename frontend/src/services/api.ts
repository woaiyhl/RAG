import axios from "axios";
import type { AnswerMode, RagMetrics, RagStreamChunk, RegenerationInfo } from "../types/rag";
import { consumeSSE } from "../utils/sse";

const api = axios.create({
  baseURL: "/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
});

export const uploadDocument = async (file: File) => {
  const formData = new FormData();
  formData.append("file", file);
  const response = await api.post("/rag/upload", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
  return response.data;
};

export const chat = async (query: string) => {
  const response = await api.post("/rag/chat", { query });
  return response.data;
};

export interface Document {
  id: number;
  filename: string;
  upload_time: string;
  status: string;
  file_size: number;
}

export const getDocuments = async (): Promise<Document[]> => {
  const response = await api.get("/documents/");
  return response.data;
};

export const deleteDocument = async (id: number) => {
  const response = await api.delete(`/documents/${id}`);
  return response.data;
};

type ChunkHandler = (data: RagStreamChunk) => void;
type ErrorHandler = (error: any) => void;
type FinishHandler = () => void | Promise<void>;

async function streamPost(path: string, body: object, onChunk: ChunkHandler,
  onError: ErrorHandler, onFinish: FinishHandler, signal?: AbortSignal, requireDone = true) {
  try {
    const response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), signal,
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(typeof detail.detail === "string" ? detail.detail : `请求失败 (${response.status})`);
    }
    if (!response.body) throw new Error("回答连接未建立，请重试。");
    await consumeSSE(response.body, onChunk, requireDone);
  } catch (error) { onError(error); }
  finally { await onFinish(); }
}

export const chatStream = async (
  query: string, history: Array<{ role: string; content: string }>, onChunk: ChunkHandler,
  onError: ErrorHandler, onFinish: FinishHandler, signal?: AbortSignal,
) => streamPost("/api/v1/rag/chat/stream", { query, history }, onChunk, onError, onFinish, signal, false);

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources?: string | null;
  metrics?: RagMetrics | null;
  regeneration?: RegenerationInfo | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export const getConversations = async (): Promise<Conversation[]> => {
  const response = await api.get("/conversations/");
  return response.data;
};

export const createConversation = async (title?: string): Promise<Conversation> => {
  const response = await api.post("/conversations/", { title });
  return response.data;
};

export const getConversation = async (id: string, signal?: AbortSignal): Promise<ConversationDetail> => {
  const response = await api.get(`/conversations/${id}`, { signal });
  return response.data;
};

export const deleteConversation = async (id: string) => {
  const response = await api.delete(`/conversations/${id}`);
  return response.data;
};

export const deleteMessage = async (conversationId: string, messageId: number) => {
  const response = await api.delete(`/conversations/${conversationId}/messages/${messageId}`);
  return response.data;
};

export const updateConversationTitle = async (_id: string, _title: string) => {
  // Need to implement backend logic if needed, but for now skipped
  // If backend doesn't support this yet, we might need to add it or skip.
  // I added update_conversation_title in service but no endpoint.
  // Let's stick to core features first.
};

export const chatStreamWithConversation = async (
  conversationId: string, query: string, onChunk: ChunkHandler, onError: ErrorHandler,
  onFinish: FinishHandler, signal?: AbortSignal, answerMode: AnswerMode = "auto",
) => streamPost(`/api/v1/conversations/${conversationId}/chat`, { query, answer_mode: answerMode },
  onChunk, onError, onFinish, signal);

export const regenerateMessage = async (
  conversationId: string, messageId: number, onChunk: ChunkHandler, onError: ErrorHandler,
  onFinish: FinishHandler, signal?: AbortSignal, answerMode: AnswerMode = "auto",
) => streamPost(`/api/v1/conversations/${conversationId}/messages/${messageId}/regenerate`,
  { answer_mode: answerMode }, onChunk, onError, onFinish, signal);
