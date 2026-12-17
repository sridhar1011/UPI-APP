import React, { useState } from "react";
import { CheckCircle2, KeyRound, UserCircle } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function ProfilePage() {
  const { user, refreshUser, logout } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [businessName, setBusinessName] = useState(user?.business_name || "");
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwMsg, setPwMsg] = useState("");
  const [pwErr, setPwErr] = useState("");

  async function handleProfileUpdate(e: React.FormEvent) {
    e.preventDefault();
    setProfileMsg("");
    setProfileErr("");
    try {
      await api.patch("/users/me", {
        full_name: fullName,
        phone: phone || null,
        business_name: businessName || null,
      });
      await refreshUser();
      setProfileMsg("Profile updated successfully.");
    } catch (err) {
      setProfileErr(extractApiError(err, "Failed to update profile"));
    }
  }

  async function handlePasswordChange(e: React.FormEvent) {
    e.preventDefault();
    setPwMsg("");
    setPwErr("");
    try {
      const res = await api.post<{ message: string }>("/users/me/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setPwMsg(res.data.message);
      setCurrentPassword("");
      setNewPassword("");
      setTimeout(() => logout(), 2000);
    } catch (err) {
      setPwErr(extractApiError(err, "Password update failed"));
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="card">
        <div className="mb-5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <UserCircle className="h-8 w-8 text-indigo-600" />
            <div>
              <h1 className="text-xl font-bold text-slate-900">Account Profile</h1>
              <p className="text-xs text-slate-500">
                {user?.email} · Role: <strong className="uppercase">{user?.role}</strong>
              </p>
            </div>
          </div>
          {user?.is_email_verified && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="h-3.5 w-3.5" /> Email Verified
            </span>
          )}
        </div>

        {profileErr && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{profileErr}</div>}
        {profileMsg && <div className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{profileMsg}</div>}

        <form onSubmit={handleProfileUpdate} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">Full Name</label>
              <input className="input-field" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">Mobile Number</label>
              <input
                className="input-field"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+919876543210"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Business / Display Name</label>
            <input className="input-field" value={businessName} onChange={(e) => setBusinessName(e.target.value)} />
          </div>
          <button type="submit" className="btn-primary">
            Save Profile Changes
          </button>
        </form>
      </div>

      <div className="card">
        <div className="mb-4 flex items-center gap-2">
          <KeyRound className="h-5 w-5 text-indigo-600" />
          <h2 className="text-lg font-bold text-slate-900">Change Password</h2>
        </div>

        {pwErr && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{pwErr}</div>}
        {pwMsg && <div className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{pwMsg}</div>}

        <form onSubmit={handlePasswordChange} className="space-y-4">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Current Password</label>
            <input
              type="password"
              required
              className="input-field"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">New Password</label>
            <input
              type="password"
              required
              minLength={12}
              className="input-field"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Minimum 12 chars with uppercase, lowercase, digit & symbol"
            />
          </div>
          <button type="submit" className="btn-secondary">
            Update Password &amp; Revoke Sessions
          </button>
        </form>
      </div>
    </div>
  );
}
