import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter } from "react-router-dom";
import { toast } from "sonner";
import App from "./App";
import "./index.css";
import { connectWS, onWSMessage } from "./api/ws";

const qc = new QueryClient();
connectWS();

onWSMessage((data) => {
  if (data.type === "signal") {
    const text = String(data.text ?? "");

    // Show categorised toast based on message content
    if (
      text.toLowerCase().includes("success") ||
      text.toLowerCase().includes("trade") ||
      text.toLowerCase().includes("executed")
    ) {
      toast.success(text, { duration: 6000 });
    } else if (
      text.toLowerCase().includes("waiting") ||
      text.toLowerCase().includes("pending") ||
      text.toLowerCase().includes("watchdog")
    ) {
      toast.info(text, { duration: 5000 });
    } else if (
      text.toLowerCase().includes("failed") ||
      text.toLowerCase().includes("error") ||
      text.toLowerCase().includes("rejected") ||
      text.toLowerCase().includes("expired")
    ) {
      toast.error(text, { duration: 8000 });
    } else {
      toast(text, { duration: 5000 });
    }

    // Refresh relevant queries immediately
    qc.invalidateQueries({ queryKey: ["signals"] });
    qc.invalidateQueries({ queryKey: ["pending"] });
    qc.invalidateQueries({ queryKey: ["positions"] });
    qc.invalidateQueries({ queryKey: ["stats"] });
    qc.invalidateQueries({ queryKey: ["status"] });
  }
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <HashRouter>
        <App />
      </HashRouter>
    </QueryClientProvider>
  </React.StrictMode>
);
