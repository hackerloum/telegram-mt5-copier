import { lazy, Suspense } from "react";
import { Routes, Route } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { Header } from "@/components/layout/Header";
import { Toaster } from "@/components/ui/sonner";
import { SetupGuard } from "@/components/SetupGuard";
import { UpdateChecker } from "@/components/UpdateChecker";
import { AutoUpdateBanner } from "@/components/AutoUpdateBanner";

const Dashboard     = lazy(() => import("@/pages/Dashboard"));
const Channels      = lazy(() => import("@/pages/Channels"));
const SmartScalping = lazy(() => import("@/pages/SmartScalping"));
const RiskSettings  = lazy(() => import("@/pages/RiskSettings"));
const SignalLog     = lazy(() => import("@/pages/SignalLog"));
const PendingSignals = lazy(() => import("@/pages/PendingSignals"));
const Positions     = lazy(() => import("@/pages/Positions"));
const TrialSummary  = lazy(() => import("@/pages/TrialSummary"));
const Replay        = lazy(() => import("@/pages/Replay"));
const Symbols       = lazy(() => import("@/pages/Symbols"));
const News          = lazy(() => import("@/pages/News"));
const Tools         = lazy(() => import("@/pages/Tools"));
const AISettings    = lazy(() => import("@/pages/AISettings"));

function PageLoader() {
  return (
    <div className="flex items-center justify-center h-full text-muted-foreground text-sm">
      <div className="flex items-center gap-2">
        <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        Loading…
      </div>
    </div>
  );
}

export default function App() {
  return (
    <SetupGuard>
      <UpdateChecker />
      <div className="flex h-screen overflow-hidden bg-background">
        <Sidebar />
        <div className="flex flex-col flex-1 overflow-hidden">
          <Header />
          <AutoUpdateBanner />
          <main className="flex-1 overflow-y-auto p-6">
            <Suspense fallback={<PageLoader />}>
              <Routes>
                <Route path="/"          element={<Dashboard />} />
                <Route path="/channels"  element={<Channels />} />
                <Route path="/risk"      element={<RiskSettings />} />
                <Route path="/smart"     element={<SmartScalping />} />
                <Route path="/signals"   element={<SignalLog />} />
                <Route path="/pending"   element={<PendingSignals />} />
                <Route path="/positions" element={<Positions />} />
                <Route path="/trial"     element={<TrialSummary />} />
                <Route path="/replay"    element={<Replay />} />
                <Route path="/symbols"   element={<Symbols />} />
                <Route path="/news"      element={<News />} />
                <Route path="/tools"     element={<Tools />} />
                <Route path="/ai"        element={<AISettings />} />
              </Routes>
            </Suspense>
          </main>
        </div>
        <Toaster position="bottom-right" theme="dark" richColors />
      </div>
    </SetupGuard>
  );
}
