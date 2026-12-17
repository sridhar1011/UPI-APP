import React, { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  ShieldCheck,
  UserCircle,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

export function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  async function handleLogout() {
    await logout();
    navigate("/login");
  }

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
      isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <Link to={user ? "/dashboard" : "/"} className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-sm font-black text-white shadow-sm">
              ₹
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight text-slate-900">
                UPI<span className="text-indigo-600">Pay</span>
              </span>
              <span className="ml-2 hidden rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-600 sm:inline-block">
                Merchant Link Gateway
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            {user ? (
              <>
                <NavLink to="/dashboard" className={navLinkClass}>
                  <LayoutDashboard className="h-4 w-4" /> Dashboard
                </NavLink>
                <NavLink to="/payments/new" className={navLinkClass}>
                  <PlusCircle className="h-4 w-4" /> Create Link
                </NavLink>
                <NavLink to="/transactions" className={navLinkClass}>
                  <History className="h-4 w-4" /> Transactions
                </NavLink>
                <NavLink to="/profile" className={navLinkClass}>
                  <UserCircle className="h-4 w-4" /> Profile
                </NavLink>
                {(user.role === "admin" || user.role === "support") && (
                  <NavLink to="/admin" className={navLinkClass}>
                    <ShieldCheck className="h-4 w-4" /> Admin
                  </NavLink>
                )}
                <button onClick={handleLogout} className="btn-secondary ml-2 py-2">
                  <LogOut className="h-4 w-4" /> Logout
                </button>
              </>
            ) : (
              <>
                <NavLink to="/login" className={navLinkClass}>
                  Sign in
                </NavLink>
                <Link to="/register" className="btn-primary ml-2 py-2">
                  Get Started
                </Link>
              </>
            )}
          </nav>

          <button
            onClick={() => setMobileOpen(!mobileOpen)}
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
            aria-label="Toggle Menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {mobileOpen && (
          <div className="border-t border-slate-200 bg-white px-4 py-3 md:hidden">
            <div className="flex flex-col gap-1">
              {user ? (
                <>
                  <NavLink to="/dashboard" onClick={() => setMobileOpen(false)} className={navLinkClass}>
                    Dashboard
                  </NavLink>
                  <NavLink to="/payments/new" onClick={() => setMobileOpen(false)} className={navLinkClass}>
                    Create Payment Link
                  </NavLink>
                  <NavLink to="/transactions" onClick={() => setMobileOpen(false)} className={navLinkClass}>
                    Transaction History
                  </NavLink>
                  <NavLink to="/profile" onClick={() => setMobileOpen(false)} className={navLinkClass}>
                    Profile
                  </NavLink>
                  {(user.role === "admin" || user.role === "support") && (
                    <NavLink to="/admin" onClick={() => setMobileOpen(false)} className={navLinkClass}>
                      Admin Dashboard
                    </NavLink>
                  )}
                  <button
                    onClick={() => {
                      setMobileOpen(false);
                      handleLogout();
                    }}
                    className="btn-secondary mt-2 w-full justify-center"
                  >
                    Logout
                  </button>
                </>
              ) : (
                <>
                  <Link to="/login" onClick={() => setMobileOpen(false)} className="btn-secondary w-full justify-center">
                    Sign in
                  </Link>
                  <Link to="/register" onClick={() => setMobileOpen(false)} className="btn-primary mt-1 w-full justify-center">
                    Create Account
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 lg:px-8">{children}</main>

      <footer className="border-t border-slate-200 bg-white py-5">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 text-xs text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <p>
            Authorized Payment Provider Integration (Razorpay Checkout). Supports Google Pay, PhonePe, Paytm, BHIM &amp;
            UPI apps.
          </p>
          <p className="font-medium text-slate-600">
            Security rule: Never enter UPI PIN, OTP, or bank credentials on this platform.
          </p>
        </div>
      </footer>
    </div>
  );
}
