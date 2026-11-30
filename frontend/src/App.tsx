import React, { useState, useRef, useEffect } from "react";
import {
  uploadDocument,
  createConversation,
  getConversation,
  chatStreamWithConversation,
  deleteMessage,
  regenerateMessage,
} from "./services/api";
import type { ConversationDetail } from "./services/api";
import { DocumentManager } from "./components/DocumentManager";
import { DocumentPreview, PreviewFile } from "./components/DocumentPreview";
import { Sidebar } from "./components/Sidebar";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AnswerContent } from "./components/AnswerContent";
import type { AnswerMode, RagSource } from "./types/rag";
import {
  Send,
  Upload,
  Loader2,
  Bot,
  User,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  BookOpen,
  Settings,
  Square,
  Mic,
  MicOff,
  ChevronDown,
  PanelLeftClose,
  PanelLeftOpen,
  ChevronRight,
  Copy,
  RotateCw,
  Trash2,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { ConfigProvider, Tooltip, message } from "antd";
import { useChatStore } from "./store/useChatStore";
import { useSpeechRecognition } from "./hooks/useSpeechRecognition";
import { ReferenceSidebar } from "./components/ReferenceSidebar";
import { VoiceWave } from "./components/VoiceWave";
import { Link } from "react-router-dom";
import { useRuntimeConfig } from "./context/RuntimeConfig";
import { ChatWelcome } from "./components/ChatWelcome";

// interface Message removed as it is imported from store

function historyMessages(data: ConversationDetail) {
  const previous = useChatStore.getState().conversations[data.id]?.messages || [];
  return data.messages.map(msg => ({
    id: String(msg.id), uid: previous.find(item => item.id === String(msg.id))?.uid || String(msg.id),
    role: msg.role,
    content: msg.content || (msg.role === "assistant" ? "上次请求未返回回答，请重新生成。" : ""),
    sources: msg.sources ? JSON.parse(msg.sources) : undefined,
    metrics: msg.metrics, regeneration: msg.regeneration,
  }));
}

function App() {
  const { config: runtimeConfig, refresh: refreshConfig } = useRuntimeConfig();
  const config = runtimeConfig!;
  const {
    activeId,
    setActiveId,
    conversations,
    initConversation,
    setMessages: setStoreMessages,
    addMessage,
    updateMessage,
    setLoading: setStoreLoading,
    setAbortController,
    deleteMessageFromStore,
    abortRequest,
  } = useChatStore();

  const currentConversation = activeId ? conversations[activeId] : null;
  const messages = currentConversation?.messages || [];
  const isLoading = currentConversation?.isLoading || false;

  const [input, setInput] = useState("");
  const [answerMode, setAnswerMode] = useState<AnswerMode>(() => {
    try { return localStorage.getItem("rag-answer-mode") === "knowledge" ? "knowledge" : "auto"; }
    catch { return "auto"; }
  });
  const [isUploading, setIsUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<"idle" | "success" | "error">("idle");
  const [refreshDocsTrigger, setRefreshDocsTrigger] = useState(0);
  const [isDocManagerOpen, setIsDocManagerOpen] = useState(false);
  const [isDocPreviewOpen, setIsDocPreviewOpen] = useState(false);
  const [previewFile, setPreviewFile] = useState<PreviewFile | null>(null);

  const handleViewDocument = (file: PreviewFile) => {
    setPreviewFile(file);
    setIsDocPreviewOpen(true);
  };
  // currentConversationId replaced by activeId from store
  const [refreshSidebarTrigger, setRefreshSidebarTrigger] = useState(0);
  const [isKnowledgeBaseOpen, setIsKnowledgeBaseOpen] = useState(true);
  const [isSidebarOpen, setIsSidebarOpen] = useState(() => window.matchMedia("(min-width: 768px)").matches);

  // Reference Sidebar State
  const [isRefSidebarOpen, setIsRefSidebarOpen] = useState(false);
  const [activeReferences, setActiveReferences] = useState<Array<RagSource | string>>([]);
  const [activeQuery, setActiveQuery] = useState<string>("");
  const [activeCitationId, setActiveCitationId] = useState<number>();

  const messagesEndRef = useRef<HTMLDivElement>(null);
  // abortControllerRef removed, managed by store
  const skipFetchRef = useRef(false);
  const historyRevision = useRef(0);
  const pendingCreation = useRef(false);

  // Load conversation history
  useEffect(() => {
    if (activeId) {
      if (conversations[activeId]?.isLoading) {
        // If loading, do not overwrite messages, just ensure it's initialized
        return;
      }

      if (skipFetchRef.current) {
        skipFetchRef.current = false;
        return;
      }

      // Init if not exists (though fetch will set it)
      initConversation(activeId);

      // We don't set global loading here to avoid flickering or blocking UI
      // just fetch and update
      const controller = new AbortController();
      const revision = ++historyRevision.current;
      getConversation(activeId, controller.signal)
        .then((data) => {
          if (controller.signal.aborted || revision !== historyRevision.current) return;
          setStoreMessages(activeId, historyMessages(data));
        })
        .catch((err) => {
          if (!controller.signal.aborted) console.error(err);
        });
      return () => controller.abort();
    } else {
      // activeId is null (New Chat), nothing to load
    }
  }, [activeId]);

  const hasPendingRegeneration = messages.some(msg => msg.regeneration?.status === "generating");
  useEffect(() => {
    if (!activeId || !hasPendingRegeneration || currentConversation?.isLoading) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      const revision = historyRevision.current;
      try {
        const data = await getConversation(activeId);
        if (disposed || revision !== historyRevision.current || useChatStore.getState().abortControllers[activeId]) return;
        setStoreMessages(activeId, historyMessages(data));
        if (data.messages.some(msg => msg.regeneration?.status === "generating")) timer = setTimeout(poll, 2000);
      } catch {
        if (!disposed) timer = setTimeout(poll, 4000);
      }
    };
    timer = setTimeout(poll, 1000);
    return () => { disposed = true; clearTimeout(timer); };
  }, [activeId, hasPendingRegeneration, currentConversation?.isLoading, setStoreMessages]);

  const handleNewConversation = () => {
    setActiveId(null);
    setInput("");
    // Do NOT abort requests here
  };

  // 语音输入相关逻辑
  const initialInputRef = useRef("");
  // 增加 currentTranscript 状态，用于实时显示语音内容
  const [currentTranscript, setCurrentTranscript] = useState("");

  const {
    isListening,
    isSupported,
    startListening,
    stopListening,
    error: speechError,
  } = useSpeechRecognition({
    onResult: (transcript) => {
      setCurrentTranscript(transcript);
      setInput(initialInputRef.current + transcript);
    },
    onEnd: () => {
      setCurrentTranscript("");
    },
  });

  const handleMicClick = () => {
    if (isListening) {
      stopListening();
    } else {
      initialInputRef.current = input;
      startListening();
    }
  };

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  const handleViewReferences = (sources: Array<RagSource | string>, messageId: string, citationId?: number) => {
    setActiveReferences(sources);
    setActiveCitationId(citationId);

    // Find the user query corresponding to this assistant message
    const msgIndex = messages.findIndex((m) => m.id === messageId);
    let query = "";
    if (msgIndex > 0) {
      // Look backwards for the nearest user message
      for (let i = msgIndex - 1; i >= 0; i--) {
        if (messages[i].role === "user") {
          query = messages[i].content;
          break;
        }
      }
    }
    setActiveQuery(query);
    setIsRefSidebarOpen(true);
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files?.[0]) return;

    setIsUploading(true);
    setUploadStatus("idle");
    try {
      const file = e.target.files[0];
      await uploadDocument(file);
      setUploadStatus("success");
      setRefreshDocsTrigger((prev) => prev + 1);
      setTimeout(() => setUploadStatus("idle"), 3000);

      // Add success message to chat
      let targetConversationId = activeId;
      if (!targetConversationId) {
        const newConv = await createConversation();
        targetConversationId = newConv.id;
        initConversation(targetConversationId);
        setActiveId(targetConversationId);
        skipFetchRef.current = true;
        setRefreshSidebarTrigger((prev) => prev + 1);
      }

      const successMsgId = Date.now().toString();
      addMessage(targetConversationId, {
        id: successMsgId,
        uid: successMsgId,
        role: "assistant",
        content: `### 文档解析成功\n\n已成功收录文档 "${file.name}"。我现在已经学习了其中的内容，您可以随时向我提问。`,
      });
    } catch (error) {
      console.error(error);
      setUploadStatus("error");
      setTimeout(() => setUploadStatus("idle"), 3000);
      message.error("文档上传失败");
    } finally {
      setIsUploading(false);
      refreshConfig();
    }
  };

  const handleStop = () => {
    if (activeId) {
      abortRequest(activeId);
    }
  };

  const handleCopy = (content: string) => {
    navigator.clipboard.writeText(content);
    message.success("已复制到剪贴板");
  };

  const handleDelete = async (messageId: string) => {
    if (activeId) {
      deleteMessageFromStore(activeId, messageId);
      try {
        await deleteMessage(activeId, parseInt(messageId));
        message.success("删除成功");
      } catch (error) {
        console.error("Failed to delete message:", error);
      }
    }
  };

  const handleRegenerate = async (messageId: string) => {
    const state = useChatStore.getState();
    const conversationId = state.activeId;
    if (!conversationId || state.conversations[conversationId]?.isLoading) return;
    const original = state.conversations[conversationId]?.messages.find(msg => msg.id === messageId);
    if (!original || original.role !== "assistant" || original.regeneration?.status === "generating") return;
    ++historyRevision.current;
    const controller = new AbortController();
    setAbortController(conversationId, controller);
    setStoreLoading(conversationId, true);
    updateMessage(conversationId, messageId, msg => ({
      ...msg, regeneration: { status: "generating", answer_mode: answerMode, error: null },
    }));
    let draft = "";
    let draftSources: any[] = [];
    let draftMetrics: typeof original.metrics = null;
    let attemptId: string | undefined;
    let failure: string | undefined;
    let interrupted = false;
    let committed = false;
    let reconciled = false;

    await regenerateMessage(conversationId, Number(messageId), data => {
      if (data.regeneration_id) attemptId = data.regeneration_id;
      if (data.answer_reset) { draft = ""; draftSources = []; }
      if (data.answer) draft += data.answer;
      if (data.sources) draftSources = data.sources;
      if (data.metrics) draftMetrics = data.metrics;
      if (data.error) failure = data.error;
      if (data.done && data.regeneration_state === "succeeded" && draft.trim()) {
        committed = true;
        updateMessage(conversationId, messageId, msg => ({
          ...msg, content: draft, sources: draftSources, metrics: draftMetrics,
          regeneration: { id: attemptId, status: "succeeded", answer_mode: answerMode, error: null },
        }));
      }
    }, error => {
      interrupted = error?.name === "AbortError";
      if (interrupted) failure = "重新生成已停止，原回答已保留。";
      else failure ||= error instanceof Error ? error.message : "重新生成失败，请重试。";
    }, async () => {
      try {
        const data = await getConversation(conversationId);
        const saved = historyMessages(data).find(msg => msg.id === messageId);
        if (saved) {
          const savedAttempt = saved.regeneration;
          reconciled = !!savedAttempt?.id && (savedAttempt.id === attemptId ||
            (!attemptId && savedAttempt.id !== original.regeneration?.id));
          updateMessage(conversationId, messageId, current => ({
            ...current, ...saved, uid: current.uid,
            regeneration: reconciled || committed ? savedAttempt : current.regeneration,
          }));
        }
      } catch {
        failure ||= "暂时无法同步生成结果，请刷新会话确认；原回答仍保留。";
      } finally {
        if (failure && !reconciled && !committed) updateMessage(conversationId, messageId, msg => ({
          ...msg, regeneration: {
            id: attemptId, status: interrupted ? "interrupted" : "failed", error: failure,
          },
        }));
        setStoreLoading(conversationId, false);
        setAbortController(conversationId, null);
        setRefreshSidebarTrigger(value => value + 1);
      }
    }, controller.signal, answerMode);
  };

  const handleSend = async (overrideInput?: string | React.SyntheticEvent) => {
    const textToSend = typeof overrideInput === "string" ? overrideInput : input;
    // Check global loading or specific loading?
    // We should prevent sending if THIS conversation is loading.
    // But since handleSend is usually triggered from UI where activeId is set...
    const state = useChatStore.getState();
    const conversationId = state.activeId;
    if (!textToSend.trim() || pendingCreation.current || (conversationId && state.conversations[conversationId]?.isLoading)) return;
    ++historyRevision.current;
    pendingCreation.current = true;

    const userMessage = textToSend;
    if (textToSend === input) setInput("");

    const tempId = Date.now().toString();

    // We need a conversation ID. If none, create one.
    let targetConversationId = conversationId;

    try {
      if (!targetConversationId) {
        const newConv = await createConversation();
        targetConversationId = newConv.id;
        initConversation(targetConversationId);
        setActiveId(targetConversationId);
        skipFetchRef.current = true;
        setRefreshSidebarTrigger((prev) => prev + 1);
      }

      // Optimistic updates
      addMessage(targetConversationId, {
        id: tempId,
        uid: tempId,
        role: "user",
        content: userMessage,
      });
      setStoreLoading(targetConversationId, true);

      const controller = new AbortController();
      setAbortController(targetConversationId, controller);
      pendingCreation.current = false;

      const assistantMsgId = (Date.now() + 1).toString();
      const assistantMsgUid = assistantMsgId; // UID stays constant
      let currentAssistantId = assistantMsgId; // Mutable ID reference

      addMessage(targetConversationId, {
        id: assistantMsgId,
        uid: assistantMsgUid,
        role: "assistant",
        content: "",
      });

      await chatStreamWithConversation(
        targetConversationId,
        userMessage,
        (data) => {
          if (data.answer_reset) {
            updateMessage(targetConversationId!, currentAssistantId, msg => ({ ...msg, content: "", sources: undefined }));
          }
          if (data.metrics) {
            updateMessage(targetConversationId!, currentAssistantId, msg => ({ ...msg, metrics: data.metrics }));
          }
          if (data.status) {
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              status: data.status,
            }));
          }
          if (data.error) {
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              status: undefined,
              content: msg.content + `\n\n❌ 错误: ${data.error}`,
            }));
          }
          if (data.answer) {
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              status: undefined,
              content: msg.content + data.answer,
            }));
          }
          if (data.sources) {
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              sources: data.sources,
            }));
          }
          if (data.message_id) {
            const newId = data.message_id.toString();
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              id: newId,
            }));
            currentAssistantId = newId;
          }
          if (data.user_message_id) {
            updateMessage(targetConversationId!, tempId, (msg) => ({
              ...msg,
              id: data.user_message_id!.toString(),
            }));
          }
        },
        (error) => {
          if (error.name === "AbortError") {
            updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
              ...msg,
              status: undefined,
              content: msg.content || "已停止生成。",
            }));
            return;
          }
          console.error(error);
          updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
            ...msg,
            status: undefined,
            content: msg.content + `\n\n❌ ${error instanceof Error ? error.message : "发生错误，请重试。"}`,
          }));
        },
        () => {
          updateMessage(targetConversationId!, currentAssistantId, (msg) => ({
            ...msg,
            status: undefined,
            content: msg.content || "本次请求未返回回答，请重新生成。",
          }));
          setStoreLoading(targetConversationId!, false);
          setAbortController(targetConversationId!, null);
          setRefreshSidebarTrigger((prev) => prev + 1);
        },
        controller.signal,
        answerMode,
      );
    } catch (error) {
      pendingCreation.current = false;
      console.error(error);
      if (targetConversationId) {
        setStoreLoading(targetConversationId, false);
        const errorMsgId = Date.now().toString();
        addMessage(targetConversationId, {
          id: errorMsgId,
          uid: errorMsgId,
          role: "assistant",
          content: "❌ 抱歉，遇到了一些问题，请稍后重试。",
        });
      }
    }
  };

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#4f46e5",
        },
      }}
    >
      <div className="flex h-dvh bg-gray-100 font-sans overflow-hidden">
        {isSidebarOpen && <button className="fixed inset-0 bg-gray-950/40 z-20 md:hidden" aria-label="关闭侧边栏" onClick={() => setIsSidebarOpen(false)} />}
        {/* Sidebar - Dark Modern */}
        <motion.div
          initial={false}
          animate={{ width: isSidebarOpen ? 320 : 0 }}
          transition={{ duration: 0.3, ease: "easeInOut" }}
          className="bg-gray-900 text-white flex flex-col shadow-2xl z-30 overflow-hidden absolute inset-y-0 left-0 md:relative shrink-0"
        >
          <div className="w-80 h-full flex flex-col">
            <div className="p-6 border-b border-gray-800 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="bg-primary-600 p-2 rounded-xl shadow-lg shadow-primary-900/20">
                  <Bot className="w-6 h-6 text-white" />
                </div>
                <div>
                  <Link to="/" className="text-xl font-bold tracking-tight">RAG Knowledge</Link>
                  <p className="text-xs text-gray-400 font-medium">{config.demo_mode ? "研发知识助手 · 公开演示" : "研发知识助手"}</p>
                </div>
              </div>
              <button
                onClick={() => setIsSidebarOpen(false)}
                className="text-gray-500 hover:text-white transition-colors p-1 rounded-md hover:bg-gray-800"
                title="收起侧边栏"
              >
                <PanelLeftClose className="w-5 h-5" />
              </button>
            </div>

            <Sidebar
              currentConversationId={activeId}
              onSelectConversation={(id) => { setActiveId(id); if (window.innerWidth < 768) setIsSidebarOpen(false); }}
              onNewConversation={() => { handleNewConversation(); if (window.innerWidth < 768) setIsSidebarOpen(false); }}
              refreshTrigger={refreshSidebarTrigger}
            />

            <div className="border-t border-gray-800 bg-gray-900/50 flex-shrink-0">
              <button
                onClick={() => setIsKnowledgeBaseOpen(!isKnowledgeBaseOpen)}
                className="w-full flex items-center justify-between p-4 hover:bg-gray-800/50 transition-colors group"
              >
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wider group-hover:text-gray-400 transition-colors">
                  {config.demo_mode ? "示例知识库" : "知识库管理"}
                </h3>
                <ChevronDown
                  className={`w-4 h-4 text-gray-500 transition-transform duration-300 ease-in-out ${
                    isKnowledgeBaseOpen ? "transform rotate-180" : ""
                  }`}
                />
              </button>

              <AnimatePresence initial={false}>
                {isKnowledgeBaseOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: "auto", opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.3, ease: [0.4, 0, 0.2, 1] }}
                    className="overflow-hidden"
                  >
                    <div className="px-4 pb-4 space-y-4">
                      {!config.demo_mode && <div className="space-y-2">
                        <label
                          className={`
                        group flex flex-col items-center justify-center w-full h-20 
                        border-2 border-dashed rounded-xl cursor-pointer transition-all duration-200
                        ${
                          uploadStatus === "error"
                            ? "border-red-500/50 bg-red-500/10"
                            : uploadStatus === "success"
                              ? "border-green-500/50 bg-green-500/10"
                              : "border-gray-700 hover:border-primary-500 hover:bg-gray-800/50"
                        }
                      `}
                        >
                          <div className="flex items-center gap-2">
                            {isUploading ? (
                              <Loader2 className="w-5 h-5 text-primary-500 animate-spin" />
                            ) : uploadStatus === "success" ? (
                              <CheckCircle2 className="w-5 h-5 text-green-500" />
                            ) : uploadStatus === "error" ? (
                              <AlertCircle className="w-5 h-5 text-red-500" />
                            ) : (
                              <Upload className="w-5 h-5 text-gray-500 group-hover:text-primary-400 transition-colors" />
                            )}

                            <span className="text-xs text-gray-400 group-hover:text-gray-300 font-medium">
                              {isUploading
                                ? "正在解析..."
                                : uploadStatus === "success"
                                  ? "上传成功"
                                  : uploadStatus === "error"
                                    ? "上传失败"
                                    : "上传文档 (PDF/TXT/MD)"}
                            </span>
                          </div>
                          <input
                            type="file"
                            className="hidden"
                            onChange={handleUpload}
                            accept=".pdf,.txt,.md"
                            disabled={isUploading}
                          />
                        </label>
                      </div>}

                      <button
                        onClick={() => setIsDocManagerOpen(true)}
                        className="w-full flex items-center gap-3 px-3 py-2 bg-gray-800/50 border border-gray-700 rounded-lg hover:bg-gray-800 hover:border-primary-500/50 transition-all group"
                      >
                        <Settings className="w-4 h-4 text-gray-400 group-hover:text-primary-400" />
                        <span className="text-xs text-gray-300 font-medium group-hover:text-white">
                          {config.demo_mode ? "浏览示例文档" : "管理文档列表"}
                        </span>
                      </button>

                      <div className="flex items-center gap-2 text-gray-500 text-xs pt-2 border-t border-gray-800">
                        <div className="w-1.5 h-1.5 rounded-full bg-green-500"></div>
                        {config.document_count} 篇已收录文档{config.mock_mode ? " · 模拟交互" : ""}
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </motion.div>

        <DocumentManager
          open={isDocManagerOpen}
          onClose={() => {
            setIsDocManagerOpen(false);
          }}
          refreshTrigger={refreshDocsTrigger}
          readOnly={config.demo_mode}
        />

        <DocumentPreview
          open={isDocPreviewOpen}
          onClose={() => setIsDocPreviewOpen(false)}
          previewFile={previewFile}
        />

        <ReferenceSidebar
          isOpen={isRefSidebarOpen}
          onClose={() => setIsRefSidebarOpen(false)}
          sources={activeReferences}
          query={activeQuery}
          selectedCitationId={activeCitationId}
          onViewDocument={handleViewDocument}
        />

        {/* Main Chat Area */}
        <div className="flex-1 min-w-0 flex flex-col relative bg-white">
          {/* Header (Optional, mostly for mobile but good for spacing) */}
          <div className="h-16 shrink-0 border-b border-gray-100 flex items-center justify-between px-4 md:px-8 bg-white/80 backdrop-blur-md sticky top-0 z-10">
            <div className="flex items-center gap-4">
              {!isSidebarOpen && (
                <button
                  onClick={() => setIsSidebarOpen(true)}
                  className="text-gray-500 hover:text-primary-600 transition-colors p-1.5 rounded-md hover:bg-gray-100"
                  title="展开侧边栏"
                >
                  <PanelLeftOpen className="w-5 h-5" />
                </button>
              )}
              <h2 className="text-gray-700 font-semibold flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-primary-500" />
                AI 问答助手
              </h2>
            </div>
            <Link to="/" className="text-sm text-gray-500 hover:text-primary-700 py-3">项目首页</Link>
          </div>

          {/* Messages */}
          <div className="flex-1 min-h-0 overflow-y-auto px-4 md:px-8 py-6 space-y-8 scroll-smooth">
            {messages.length === 0 && (
              <ChatWelcome config={config} onQuestion={handleSend} />
            )}

            <AnimatePresence>
              {messages.map((msg) => (
                <motion.div
                  key={msg.uid}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                  className={`flex gap-5 ${
                    msg.role === "user" ? "justify-end" : "justify-start max-w-4xl"
                  }`}
                >
                  {msg.role === "assistant" && (
                    <div className="w-10 h-10 rounded-full bg-gradient-to-br from-primary-500 to-primary-600 flex items-center justify-center flex-shrink-0 shadow-lg shadow-primary-500/20 text-white mt-1">
                      <Bot className="w-6 h-6" />
                    </div>
                  )}

                  <div className={`flex flex-col space-y-2 max-w-[85%]`}>
                    {msg.regeneration?.status === "generating" && <p className="flex items-center gap-2 text-xs text-sky-700" role="status">
                      <Loader2 size={14} className="animate-spin" />正在重新生成，原回答已保留
                    </p>}
                    {(msg.regeneration?.status === "failed" || msg.regeneration?.status === "interrupted") && <p className="text-xs leading-6 text-amber-700" role="status">
                      {msg.regeneration.error || "重新生成未完成"}
                      {!msg.regeneration.error?.includes("原回答") && " 原回答已保留，可再次重新生成。"}
                    </p>}
                    <div
                      className={`
                    rounded-2xl px-6 shadow-sm
                    ${msg.content?.includes("### 文档解析成功") ? "py-3" : "py-4"}
                    ${
                      msg.role === "user"
                        ? "bg-gray-900 text-white rounded-br-sm"
                        : "bg-white border border-gray-100 text-gray-800 rounded-bl-sm shadow-md"
                    }
                  `}
                    >
                      {msg.role === "assistant" && !msg.content && isLoading && msg.uid === messages[messages.length - 1]?.uid ? (
                        <div className="flex items-center gap-2 h-5">
                          {msg.status ? (
                            <span className="text-gray-400 text-xs flex items-center gap-2">
                              <Loader2 className="w-3 h-3 animate-spin" />
                              {msg.status}
                            </span>
                          ) : (
                            <>
                              <div
                                className="w-1.5 h-1.5 bg-primary-400 rounded-full animate-bounce"
                                style={{ animationDelay: "0ms" }}
                              />
                              <div
                                className="w-1.5 h-1.5 bg-primary-400 rounded-full animate-bounce"
                                style={{ animationDelay: "150ms" }}
                              />
                              <div
                                className="w-1.5 h-1.5 bg-primary-400 rounded-full animate-bounce"
                                style={{ animationDelay: "300ms" }}
                              />
                            </>
                          )}
                        </div>
                      ) : (
                        msg.role === "assistant" ? <AnswerContent content={msg.content} sources={msg.sources}
                          onCitation={id => handleViewReferences(msg.sources || [], msg.id, id)} />
                          : <ReactMarkdown className="prose prose-sm max-w-none prose-invert" remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                      )}
                    </div>

                    {msg.sources && msg.sources.length > 0 && (
                      <div className="mt-2">
                        <button
                          onClick={() => handleViewReferences(msg.sources!, msg.id)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-gray-50 hover:bg-gray-100 border border-gray-200 rounded-full text-xs font-medium text-gray-600 transition-colors group"
                        >
                          <BookOpen className="w-3.5 h-3.5 text-gray-400 group-hover:text-primary-500 transition-colors" />
                          参考 {msg.sources.length} 处来源
                          <ChevronRight className="w-3 h-3 text-gray-400 group-hover:text-gray-600 transition-colors" />
                        </button>
                      </div>
                    )}

                    {msg.role === "assistant" && msg.metrics && <p className="text-xs text-gray-500">
                      {{ knowledge: "知识库资料", web: "网络资料", general: "通用知识", mock: "模拟回答" }[msg.metrics.source_type]}
                      {Number.isFinite(msg.metrics.total_ms) ? ` · 用时 ${(msg.metrics.total_ms / 1000).toFixed(1)} 秒` : ""}
                    </p>}

                    {msg.role === "assistant" &&
                      !isLoading &&
                      !msg.content.includes("### 文档解析成功") && (
                        <div className="flex items-center gap-4 mt-2 ml-1">
                          {msg.content && (
                            <Tooltip title="复制内容">
                              <button
                                onClick={() => handleCopy(msg.content)}
                                className="flex items-center gap-1 text-gray-400 hover:text-gray-600 transition-colors"
                              >
                                <Copy className="w-4 h-4" />
                                <span className="text-xs">复制</span>
                              </button>
                            </Tooltip>
                          )}
                          <Tooltip title="重新生成">
                            <button
                              onClick={() => handleRegenerate(msg.id)}
                              disabled={msg.regeneration?.status === "generating"}
                              className="flex items-center gap-1 text-gray-400 hover:text-gray-600 transition-colors"
                            >
                              <RotateCw className="w-4 h-4" />
                              <span className="text-xs">重新生成</span>
                            </button>
                          </Tooltip>
                          <Tooltip title="删除消息">
                            <button
                              onClick={() => handleDelete(msg.id)}
                              className="flex items-center gap-1 text-gray-400 hover:text-red-500 transition-colors"
                            >
                              <Trash2 className="w-4 h-4" />
                              <span className="text-xs">删除</span>
                            </button>
                          </Tooltip>
                        </div>
                      )}
                  </div>

                  {msg.role === "user" && (
                    <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center flex-shrink-0 mt-1 border border-white shadow-sm">
                      <User className="w-6 h-6 text-gray-500" />
                    </div>
                  )}
                </motion.div>
              ))}
            </AnimatePresence>

            <div ref={messagesEndRef} className="h-4" />
          </div>

          {/* Input Area */}
          <div className="p-3 md:p-6 bg-white border-t border-gray-100">
            <div className="max-w-4xl mx-auto mb-3 flex justify-end">
              <select aria-label="回答范围" value={answerMode} disabled={isLoading} onChange={event => {
                const mode = event.target.value as AnswerMode;
                setAnswerMode(mode);
                try { localStorage.setItem("rag-answer-mode", mode); } catch { /* Storage is optional. */ }
              }}
                className="rounded-lg border border-gray-200 bg-white px-3 py-2 text-xs text-gray-600 min-h-10"
                title="仅知识库会在资料不足时说明无法回答；允许联网补充会尝试网络与通用知识。">
                <option value="auto">允许联网补充</option><option value="knowledge">仅知识库</option>
              </select>
            </div>
            <div className="max-w-4xl mx-auto relative">
              {isListening ? (
                <div className="w-full pl-6 pr-32 py-4 bg-white border-2 border-primary-500/50 rounded-full flex items-center shadow-lg shadow-primary-500/10 h-[58px] transition-all duration-300 overflow-hidden">
                  <VoiceWave />
                  <span className="ml-3 text-gray-500 truncate text-sm flex-1">
                    {currentTranscript || "我在听，请继续 ..."}
                  </span>
                </div>
              ) : (
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && handleSend()}
                  aria-label="输入问题"
                  placeholder={config.demo_mode ? "围绕 Atlas 示例资料提问…" : "输入关于文档的问题…"}
                  className="w-full pl-6 pr-32 py-4 bg-gray-50 border border-gray-200 rounded-full focus:outline-none focus:ring-2 focus:ring-primary-500/20 focus:border-primary-500 transition-all shadow-sm text-gray-700 placeholder-gray-400"
                  disabled={isLoading}
                />
              )}
              <div className="absolute right-2 top-2 bottom-2 flex items-center gap-2">
                {isSupported && (
                  <Tooltip
                    title={
                      speechError ? (
                        <span className="text-red-500 flex items-center gap-1">
                          <AlertCircle className="w-3 h-3" />
                          {speechError}
                        </span>
                      ) : isListening ? (
                        "点击停止录音"
                      ) : (
                        "点击开始录音"
                      )
                    }
                  >
                    <button
                      onClick={handleMicClick}
                      aria-label={isListening ? "停止录音" : "开始录音"}
                      className={`h-full aspect-square rounded-full flex items-center justify-center transition-all shadow-sm active:scale-95 ${
                        isListening
                          ? "bg-red-500 text-white animate-pulse ring-4 ring-red-200"
                          : "bg-gray-100 text-gray-500 hover:bg-gray-200 hover:text-gray-700"
                      } ${speechError ? "border-red-500 border bg-red-50" : ""}`}
                    >
                      {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
                    </button>
                  </Tooltip>
                )}

                {isLoading ? (
                  <button
                    onClick={handleStop}
                    className="h-full px-6 bg-red-500 text-white rounded-full hover:bg-red-600 flex items-center gap-2 transition-all shadow-md hover:shadow-lg active:scale-95"
                  >
                    <span className="text-sm font-medium">停止</span>
                    <Square className="w-4 h-4 fill-current" />
                  </button>
                ) : (
                  <button
                    onClick={handleSend}
                    disabled={!input.trim()}
                    className="h-full px-6 bg-gray-900 text-white rounded-full hover:bg-gray-800 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 transition-all shadow-md hover:shadow-lg active:scale-95"
                  >
                    <span className="text-sm font-medium">发送</span>
                    <Send className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>
            <p className="text-center text-xs text-gray-400 mt-3">
              AI 生成内容仅供参考，请以原始文档为准
            </p>
          </div>
        </div>
      </div>
    </ConfigProvider>
  );
}

export default App;
