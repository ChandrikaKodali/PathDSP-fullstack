import React, { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Database,
  Dna,
  FlaskConical,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/predict", label: "Drug Sensitivity Prediction", icon: Activity },
  { to: "/history", label: "Prediction History", icon: History },
  { to: "/drugs", label: "Drug Database", icon: FlaskConical },
  { to: "/cell-lines", label: "Cancer Cell Lines", icon: Dna },
  { to: "/pathways", label: "Pathway Analysis", icon: GitBranch },
  { to: "/explainability", label: "Explainable AI", icon: Sparkles },
  { to: "/performance", label: "Model Performance", icon: BarChart3 },
  { to: "/datasets", label: "Dataset Management", icon: Database },
  { to: "/profile", label: "Profile", icon: User },
  { to: "/settings", label: "Settings", icon: Settings },
];

const ROUTE_TITLES = {
  "/dashboard": "Dashboard",
  "/predict": "Drug Sensitivity Prediction",
  "/history": "Prediction History",
  "/drugs": "Drug Database",
  "/cell-lines": "Cancer Cell Lines",
  "/pathways": "Pathway Analysis",
  "/explainability": "Explainable AI (SHAP)",
  "/performance": "Model Performance",
  "/datasets": "Dataset Management",
  "/profile": "Researcher Profile",
  "/settings": "Settings",
};

export default function AppLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [quickSearch, setQuickSearch] = useState("");
  const [showNotifs, setShowNotifs] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);

  const pathBase = "/" + (location.pathname.split("/")[1] || "dashboard");
  const pageTitle = location.pathname.startsWith("/predictions/")
    ? "Prediction Results"
    : ROUTE_TITLES[pathBase] || "PathDSP Workspace";

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const handleQuickSearchSubmit = (e) => {
    e.preventDefault();
    if (!quickSearch.trim()) return;
    navigate(`/drugs?search=${encodeURIComponent(quickSearch.trim())}`);
    setQuickSearch("");
  };

  const SidebarContent = (
    <div className="flex h-full flex-col bg-navy-900 text-slate-200">
      <div className="flex h-16 items-center justify-between border-b border-white/10 px-4">
        <Link to="/dashboard" className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-tealsci-600 text-white shadow">
            <Dna className="h-5 w-5" />
          </div>
          {!collapsed && (
            <div className="truncate">
              <div className="text-base font-bold tracking-tight text-white">PathDSP</div>
              <div className="text-[10px] uppercase tracking-wider text-tealsci-500">
                Research Platform
              </div>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="hidden rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white lg:inline-flex"
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? "bg-tealsci-600 text-white shadow-sm"
                  : "text-slate-300 hover:bg-white/10 hover:text-white"
              }`
            }
            title={collapsed ? label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-white/10 p-2.5">
        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-rose-300 transition hover:bg-rose-500/15 hover:text-rose-200"
          title="Logout"
        >
          <LogOut className="h-4 w-4 shrink-0" />
          {!collapsed && <span>Logout</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#f4f8fc]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden shrink-0 transition-all duration-200 lg:block ${
          collapsed ? "w-[72px]" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{SidebarContent}</div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 rounded-md p-1 text-slate-300 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
            {SidebarContent}
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
          <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-6">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setMobileOpen(true)}
                className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
                aria-label="Open menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div>
                <div className="flex items-center gap-1.5 text-xs text-slate-500">
                  <Link to="/dashboard" className="hover:text-tealsci-600">
                    PathDSP
                  </Link>
                  <span>/</span>
                  <span className="font-medium text-slate-700">{pageTitle}</span>
                </div>
                <h1 className="text-base font-bold text-navy-900 sm:text-lg">{pageTitle}</h1>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <form onSubmit={handleQuickSearchSubmit} className="relative hidden md:block">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={quickSearch}
                  onChange={(e) => setQuickSearch(e.target.value)}
                  placeholder="Search drugs or targets..."
                  className="w-56 rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-9 pr-3 text-sm text-slate-800 focus:border-tealsci-600 focus:bg-white focus:outline-none"
                />
              </form>

              {/* Notifications */}
              <div className="relative">
                <button
                  onClick={() => {
                    setShowNotifs((v) => !v);
                    setShowProfileMenu(false);
                  }}
                  className="relative rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
                  aria-label="Notifications"
                >
                  <Bell className="h-4 w-4" />
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-tealsci-500" />
                </button>
                {showNotifs && (
                  <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-4 shadow-lg">
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      System Research Notice
                    </div>
                    <p className="text-xs leading-relaxed text-slate-600">
                      PathDSP is a computational research platform implementing Tang &amp; Gottlieb (2021).
                      Verify dataset provenance in Dataset Management before interpreting model outputs.
                    </p>
                  </div>
                )}
              </div>

              {/* User Profile Dropdown */}
              <div className="relative">
                <button
                  onClick={() => {
                    setShowProfileMenu((v) => !v);
                    setShowNotifs(false);
                  }}
                  className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm hover:bg-slate-50"
                >
                  <div className="flex h-7 w-7 items-center justify-center rounded-full bg-navy-800 text-xs font-bold text-white">
                    {(user?.full_name || "R").slice(0, 1).toUpperCase()}
                  </div>
                  <span className="hidden max-w-[120px] truncate font-medium text-slate-700 sm:inline">
                    {user?.full_name || "Researcher"}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </button>
                {showProfileMenu && (
                  <div className="absolute right-0 mt-2 w-52 rounded-xl border border-slate-200 bg-white py-1.5 shadow-lg">
                    <div className="border-b border-slate-100 px-4 py-2">
                      <div className="truncate text-xs font-semibold text-navy-900">{user?.full_name}</div>
                      <div className="truncate text-[11px] text-slate-500">{user?.email}</div>
                    </div>
                    <Link
                      to="/profile"
                      onClick={() => setShowProfileMenu(false)}
                      className="block px-4 py-2 text-sm text-slate-700 hover:bg-slate-50"
                    >
                      Profile
                    </Link>
                    <Link
                      to="/settings"
                      onClick={() => setShowProfileMenu(false)}
                      className="block px-4 py-2 text-sm text-slate-700 hover:bg-slate-50"
                    >
                      Settings
                    </Link>
                    <button
                      onClick={handleLogout}
                      className="w-full px-4 py-2 text-left text-sm text-rose-600 hover:bg-rose-50"
                    >
                      Logout
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
