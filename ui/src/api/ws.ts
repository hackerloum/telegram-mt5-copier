type Handler = (data: Record<string, unknown>) => void;
const handlers: Handler[] = [];
let socket: WebSocket | null = null;

export function connectWS() {
  if (socket) return;
  socket = new WebSocket("ws://localhost:8765/ws");
  socket.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      handlers.forEach((h) => h(data));
    } catch {}
  };
  socket.onclose = () => {
    socket = null;
    setTimeout(connectWS, 3000);
  };
}

export function onWSMessage(handler: Handler) {
  handlers.push(handler);
  return () => {
    const idx = handlers.indexOf(handler);
    if (idx >= 0) handlers.splice(idx, 1);
  };
}
