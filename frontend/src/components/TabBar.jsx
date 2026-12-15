import { NavLink } from "react-router-dom";
import { Home, CalendarDays } from "lucide-react";

const tabs = [
  { to: "/", label: "Home", icon: Home, id: "home" },
  { to: "/week", label: "My week", icon: CalendarDays, id: "week" },
];

export const TAB_BAR_H = "calc(64px + env(safe-area-inset-bottom))";

export function TabBar() {
  return (
    <nav className="fixed inset-x-0 bottom-0 z-40 bg-white/90 backdrop-blur-xl border-t border-[var(--line)] pb-[env(safe-area-inset-bottom)]" data-testid="tab-bar">
      <div className="mx-auto max-w-xl grid grid-cols-2 h-16">
        {tabs.map(({ to, label, icon: Icon, id }) => (
          <NavLink key={id} to={to} end replace data-testid={`tab-${id}`}
            className={({ isActive }) => `flex flex-col items-center justify-center gap-1 text-[11px] font-semibold transition-colors ${isActive ? "text-[var(--teal)]" : "text-[var(--ink-3)]"}`}>
            {({ isActive }) => (
              <>
                <span className={`h-8 w-14 rounded-full grid place-items-center transition-colors ${isActive ? "bg-[var(--ok-bg)]" : ""}`}><Icon size={20} strokeWidth={isActive ? 2.4 : 2} /></span>
                {label}
              </>
            )}
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
