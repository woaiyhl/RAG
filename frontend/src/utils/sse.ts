export async function consumeSSE<T extends { done?: boolean }>(
  body: ReadableStream<Uint8Array>,
  onChunk: (value: T) => void,
  requireDone = true,
) {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "";
  let lines: string[] = [];
  let completed = false;
  let ended = false;

  function dispatch() {
    if (!lines.length) return;
    const value = lines.join("\n");
    lines = [];
    if (value === "[DONE]") { completed = true; return; }
    let event: T;
    try { event = JSON.parse(value) as T; }
    catch { throw new Error("服务器返回了无法解析的流式数据，请重试。"); }
    if (event.done) completed = true;
    onChunk(event);
  }

  function line(value: string) {
    const content = value.replace(/\r$/, "");
    if (content === "") { dispatch(); return; }
    if (content.startsWith("data:")) lines.push(content.slice(5).replace(/^ /, ""));
  }

  try {
    while (true) {
      const result = await reader.read();
      if (result.done) {
        ended = true;
        buffer += decoder.decode();
        if (buffer) line(buffer);
        dispatch();
        break;
      }
      buffer += decoder.decode(result.value, { stream: true });
      let boundary: number;
      while ((boundary = buffer.indexOf("\n")) !== -1) {
        line(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 1);
      }
    }
    if (requireDone && !completed) throw new Error("回答连接中断，未收到完成确认，请重试。");
  } finally {
    if (!ended) await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
