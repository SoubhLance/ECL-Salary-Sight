import { useState } from "react";
import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import {
  Wallet,
  TrendingDown,
  Banknote,
  FileText,
  Bell,
  LogOut,
  User,
  LayoutDashboard,
  Receipt,
  ClipboardList,
  Calendar,
} from "lucide-react";

import DashboardOverview from "@/components/dashboard/DashboardOverview";
import EmployeeTable from "@/components/dashboard/EmployeeTable";
import PayrollTab from "@/components/dashboard/PayrollTab";
import ReportsTab from "@/components/dashboard/ReportsTab";
import FinancialYearReportTab from "@/components/dashboard/FinancialYearReportTab";
import UploadDataModal from "@/components/dashboard/UploadDataModal";

import eclLogo from "@/assets/ecl-logo.png";

type TabType = "dashboard" | "payroll" | "reports" | "fy-report";

const Dashboard = () => {
  const { logout, user } = useAuth();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<TabType>("dashboard");

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const tabs = [
    { id: "dashboard" as TabType, label: "Dashboard", icon: LayoutDashboard },
    { id: "payroll" as TabType, label: "Payroll", icon: Receipt },
    { id: "reports" as TabType, label: "Reports", icon: ClipboardList },
    { id: "fy-report" as TabType, label: "FY Report", icon: Calendar },
  ];

  return (
    <div className="min-h-screen bg-background">
      {/* HEADER (unchanged) */}
      <motion.header className="bg-card border-b border-border sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-8">
            <img
              src={eclLogo}
              alt="ECL"
              className="h-10 cursor-pointer"
              onClick={() => setActiveTab("dashboard")}
            />
            <nav className="hidden md:flex gap-1">
              {tabs.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-4 py-2 rounded-lg text-sm flex gap-2 ${
                    activeTab === tab.id
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-muted"
                  }`}
                >
                  <tab.icon className="w-4 h-4" />
                  {tab.label}
                </button>
              ))}
              <UploadDataModal />
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <Bell className="w-5 h-5 text-muted-foreground" />
            <span className="text-sm">{user?.employeeId || "Admin"}</span>
            <button onClick={handleLogout} className="text-destructive">
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </motion.header>

      {/* MAIN */}
      <main className="max-w-7xl mx-auto px-4 py-6">
        {/* Cards and charts come pre-aggregated from /dashboard/* (FY-based). */}
        {activeTab === "dashboard" && <DashboardOverview />}

        {activeTab === "payroll" && <PayrollTab />}
        {activeTab === "reports" && <ReportsTab />}
        {activeTab === "fy-report" && <FinancialYearReportTab />}
      </main>
    </div>
  );
};

export default Dashboard;
