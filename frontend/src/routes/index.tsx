import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ShieldOff } from "lucide-react";
import AppLayout from "@/layouts/AppLayout";
import SectionLayout, { FirstTab } from "@/layouts/SectionLayout";
import { useAuth } from "@/services/auth";
import { EmptyState, Spinner } from "@/components/ui";
import { LoginPage, ForgotPasswordPage, ResetPasswordPage } from "@/pages/AuthPages";
import { MOVED, SECTIONS, type Section } from "./sections";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Agreements = lazy(() => import("@/pages/Agreements"));
const Requests = lazy(() => import("@/pages/Requests"));
const Repository = lazy(() => import("@/pages/Repository"));
const UploadPage = lazy(() => import("@/pages/Upload"));
const CreateDocument = lazy(() => import("@/pages/CreateDocument"));
const Workspace = lazy(() => import("@/pages/workspace/Workspace"));
const Assistant = lazy(() => import("@/pages/Assistant"));
const CalendarPage = lazy(() => import("@/pages/Calendar"));
const Reports = lazy(() => import("@/pages/Reports"));
const Profile = lazy(() => import("@/pages/Profile"));
// My tasks
const MyReviews = lazy(() => import("@/pages/MyReviews"));
const Approvals = lazy(() => import("@/pages/Approvals"));
const Notifications = lazy(() => import("@/pages/Notifications"));
// Review tools
const RiskManagement = lazy(() => import("@/pages/RiskManagement"));
const Comparison = lazy(() => import("@/pages/Comparison"));
const CompareContracts = lazy(() => import("@/pages/CrossComparison").then((m) => ({ default: m.CompareContracts })));
const ClauseAcrossContracts = lazy(() => import("@/pages/CrossComparison").then((m) => ({ default: m.ClauseAcrossContracts })));
const CommentResolution = lazy(() => import("@/pages/CommentResolution"));
const AIReview = lazy(() => import("@/pages/AIReview"));
// Tracker
const ObjectionsPage = lazy(() => import("@/pages/Tracker").then((m) => ({ default: m.ObjectionsPage })));
const OpenCommentsPage = lazy(() => import("@/pages/Tracker").then((m) => ({ default: m.OpenCommentsPage })));
const ObligationsPage = lazy(() => import("@/pages/Tracker").then((m) => ({ default: m.ObligationsPage })));
const RenewalsPage = lazy(() => import("@/pages/Tracker").then((m) => ({ default: m.RenewalsPage })));
// Library
const Templates = lazy(() => import("@/pages/knowledge/Templates"));
const ClauseLibrary = lazy(() => import("@/pages/knowledge/ClauseLibrary"));
const KnowledgeBase = lazy(() => import("@/pages/knowledge/KnowledgeBase"));
const Checklists = lazy(() => import("@/pages/knowledge/Checklists"));
const Brands = lazy(() => import("@/pages/knowledge/Brands"));
// Settings
const UsersRoles = lazy(() => import("@/pages/admin/UsersRoles"));
const RiskConfig = lazy(() => import("@/pages/admin/RiskConfig"));
const Workflows = lazy(() => import("@/pages/Workflows"));
const AuditLogs = lazy(() => import("@/pages/admin/AuditLogs"));
const SystemSettings = lazy(() => import("@/pages/admin/SystemSettings"));

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="flex h-full items-center justify-center"><Spinner /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />;
  return <>{children}</>;
}

/** Shows "Access restricted" unless the user has at least one of the given permissions. */
export function RequirePerm({ perm, children }: { perm: string | string[]; children: ReactNode }) {
  const { can } = useAuth();
  if (![perm].flat().some(can)) return <div className="p-8"><EmptyState icon={<ShieldOff className="h-6 w-6" />} title="Access restricted" description="Your role doesn't include this page. Contact a Super Admin if you need access." /></div>;
  return <>{children}</>;
}

/** Sends an old URL to its new home, keeping any ?query. */
function Moved({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={to + search} replace />;
}

const page = (el: ReactNode) => <Suspense fallback={<div className="flex h-64 items-center justify-center"><Spinner /></div>}>{el}</Suspense>;

/** Builds a section route: the tab layout, a default tab, and one child route per tab (permission-checked). */
function section(s: Section, pages: Record<string, ReactNode>) {
  return (
    <Route path={s.path.slice(1)} element={<SectionLayout section={s} />}>
      <Route index element={<FirstTab section={s} />} />
      {s.tabs.map((t) => (
        <Route key={t.path} path={t.path.split("/").pop()}
          element={page(t.perm ? <RequirePerm perm={t.perm}>{pages[t.path]}</RequirePerm> : pages[t.path])} />
      ))}
    </Route>
  );
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route element={<Protected><AppLayout /></Protected>}>
        <Route index element={page(<Dashboard />)} />
        <Route path="agreements" element={page(<Agreements />)} />
        <Route path="requests" element={page(<Requests />)} />
        <Route path="agreements/:id" element={page(<Workspace />)} />
        <Route path="repository" element={page(<Repository />)} />
        <Route path="upload" element={page(<RequirePerm perm="agreements.create"><UploadPage /></RequirePerm>)} />
        <Route path="create" element={page(<RequirePerm perm="agreements.create"><CreateDocument /></RequirePerm>)} />
        <Route path="assistant" element={page(<RequirePerm perm="assistant.use"><Assistant /></RequirePerm>)} />
        <Route path="calendar" element={page(<CalendarPage />)} />
        <Route path="reports" element={page(<RequirePerm perm="reports.read"><Reports /></RequirePerm>)} />
        <Route path="profile" element={page(<Profile />)} />

        {section(SECTIONS.tasks, {
          "/tasks/reviews": <MyReviews />, "/tasks/approvals": <Approvals />, "/tasks/notifications": <Notifications />,
        })}
        {section(SECTIONS.review, {
          "/review/risks": <RiskManagement />, "/review/compare": <Comparison />,
          "/review/compare-contracts": <CompareContracts />, "/review/clause-across": <ClauseAcrossContracts />,
          "/review/comments": <CommentResolution />, "/review/processing": <AIReview />,
        })}
        {section(SECTIONS.tracker, {
          "/tracker/objections": <ObjectionsPage />, "/tracker/comments": <OpenCommentsPage />,
          "/tracker/obligations": <ObligationsPage />, "/tracker/renewals": <RenewalsPage />,
        })}
        {section(SECTIONS.library, {
          "/library/templates": <Templates />, "/library/clauses": <ClauseLibrary />,
          "/library/knowledge": <KnowledgeBase />, "/library/checklists": <Checklists />, "/library/brands": <Brands />,
        })}
        {section(SECTIONS.settings, {
          "/settings/users": <UsersRoles />, "/settings/risk-rules": <RiskConfig />, "/settings/workflow": <Workflows />,
          "/settings/audit": <AuditLogs />, "/settings/system": <SystemSettings />,
        })}

        {Object.entries(MOVED).map(([from, to]) => <Route key={from} path={from.slice(1)} element={<Moved to={to} />} />)}
        <Route path="*" element={<div className="p-8"><EmptyState title="Page not found" description="The page you requested does not exist." /></div>} />
      </Route>
    </Routes>
  );
}
