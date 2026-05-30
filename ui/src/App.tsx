import { Routes, Route } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import { Toaster } from "@/components/ui/sonner";
import Dashboard from "@/pages/Dashboard";
import Channels from "@/pages/Channels";
import RiskSettings from "@/pages/RiskSettings";
import SignalLog from "@/pages/SignalLog";
import PendingSignals from "@/pages/PendingSignals";
import Positions from "@/pages/Positions";
import TrialSummary from "@/pages/TrialSummary";
import Replay from "@/pages/Replay";
import Symbols from "@/pages/Symbols";
import News from "@/pages/News";
import Tools from "@/pages/Tools";

export default function App() {
  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-col flex-1 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6">
          <Routes>
            <Route path="/"          element={<Dashboard />} />
            <Route path="/channels"  element={<Channels />} />
            <Route path="/risk"      element={<RiskSettings />} />
            <Route path="/signals"   element={<SignalLog />} />
            <Route path="/pending"   element={<PendingSignals />} />
            <Route path="/positions" element={<Positions />} />
            <Route path="/trial"     element={<TrialSummary />} />
            <Route path="/replay"    element={<Replay />} />
            <Route path="/symbols"   element={<Symbols />} />
            <Route path="/news"      element={<News />} />
            <Route path="/tools"     element={<Tools />} />
          </Routes>
        </main>
      </div>
      <Toaster position="bottom-right" theme="dark" richColors />
    </div>
  );
}
