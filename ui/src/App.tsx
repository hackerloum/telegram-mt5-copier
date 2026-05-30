import { Routes, Route } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import Dashboard from "@/pages/Dashboard";
import Channels from "@/pages/Channels";
import RiskSettings from "@/pages/RiskSettings";
import SignalLog from "@/pages/SignalLog";
import PendingSignals from "@/pages/PendingSignals";
import Positions from "@/pages/Positions";

function PlaceholderPage({ name }: { name: string }) {
  return (
    <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
      {name} — coming soon
    </div>
  );
}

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
            <Route path="/trial"     element={<PlaceholderPage name="Trial Summary" />} />
            <Route path="/replay"    element={<PlaceholderPage name="Replay" />} />
            <Route path="/symbols"   element={<PlaceholderPage name="Symbols" />} />
            <Route path="/news"      element={<PlaceholderPage name="News" />} />
            <Route path="/tools"     element={<PlaceholderPage name="Tools" />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
