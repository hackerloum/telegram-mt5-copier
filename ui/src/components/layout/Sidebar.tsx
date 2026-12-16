import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";
import {
  LayoutDashboard,
  Radio,
  Activity,
  ShieldCheck,
  FileText,
  Clock,
  TrendingUp,
  FlaskConical,
  RotateCcw,
  ArrowLeftRight,
  Newspaper,
  Wrench,
  Sparkles,
} from "lucide-react";

const NAV = [
  { to: "/",           label: "Dashboard",     icon: LayoutDashboard },
  { to: "/channels",   label: "Channels",      icon: Radio },
  { to: "/risk",       label: "Risk Settings", icon: ShieldCheck },
  { to: "/smart",      label: "Smart Scalping", icon: Activity },
  { to: "/signals",    label: "Signal Log",    icon: FileText },
  { to: "/pending",    label: "Pending",       icon: Clock },
  { to: "/positions",  label: "Positions",     icon: TrendingUp },
  { to: "/trial",      label: "Trial Summary", icon: FlaskConical },
  { to: "/replay",     label: "Replay",        icon: RotateCcw },
  { to: "/symbols",    label: "Symbols",       icon: ArrowLeftRight },
  { to: "/news",       label: "News",          icon: Newspaper },
  { to: "/tools",      label: "Tools",         icon: Wrench },
  { to: "/ai",         label: "AI",            icon: Sparkles },
];

export function Sidebar() {
  return (
    <aside className="w-56 shrink-0 flex flex-col bg-card border-r border-border h-screen sticky top-0">
      <div className="px-4 py-5 border-b border-border">
        <span className="text-sm font-bold text-foreground tracking-tight">TG → MT5</span>
        <p className="text-[10px] text-muted-foreground mt-0.5">Signal Copier</p>
      </div>
      <nav className="flex-1 py-3 px-2 space-y-0.5 overflow-y-auto">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors",
                isActive
                  ? "bg-accent text-foreground border-l-2 border-primary pl-[10px]"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground"
              )
            }
          >
            <Icon size={15} strokeWidth={1.75} />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
