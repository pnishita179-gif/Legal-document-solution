import { Navigate, NavLink, Outlet } from "react-router-dom";
import { ShieldOff } from "lucide-react";
import { PAGE_HINTS } from "@/components/help/content";
import { EmptyState } from "@/components/ui";
import { useAuth } from "@/services/auth";
import { allowed, type Section } from "@/routes/sections";
import { cn } from "@/utils/format";

/** A sidebar section: a row of tabs across the top, with the selected page below. */
export default function SectionLayout({ section }: { section: Section }) {
  const { can } = useAuth();
  const tabs = section.tabs.filter((t) => allowed(t, can));
  return (
    <div>
      {tabs.length > 1 && (
        <div className="sticky top-0 z-10 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur sm:px-6">
          <nav aria-label={section.label} className="mx-auto flex max-w-[1400px] gap-1 overflow-x-auto">
            {tabs.map((t) => (
              <NavLink key={t.path} to={t.path} title={PAGE_HINTS[t.path]}
                className={({ isActive }) => cn("-mb-px whitespace-nowrap border-b-2 px-3.5 py-3 text-[0.8125rem] font-semibold transition-colors",
                  isActive ? "border-primary text-primary" : "border-transparent text-slate-500 hover:text-slate-900")}>
                {t.label}
              </NavLink>
            ))}
          </nav>
        </div>
      )}
      <Outlet />
    </div>
  );
}

/** Opening a section without choosing a tab goes to the first tab the user may see. */
export function FirstTab({ section }: { section: Section }) {
  const { can } = useAuth();
  const first = section.tabs.find((t) => allowed(t, can));
  if (!first) return <div className="p-8"><EmptyState icon={<ShieldOff className="h-6 w-6" />} title="Access restricted" description="Your role doesn't include anything in this area. Contact a Super Admin if you need access." /></div>;
  return <Navigate to={first.path} replace />;
}
