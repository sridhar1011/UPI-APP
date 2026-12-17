import React, { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, UserPlus } from "lucide-react";
import { api, extractApiError } from "../api/client";

export function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [registeredEmail, setRegisteredEmail] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await api.post("/auth/register", {
        full_name: fullName,
        email,
        phone: phone || null,
        business_name: businessName || null,
        password,
      });
      setRegisteredEmail(email);
    } catch (err) {
      setError(extractApiError(err, "Registration failed"));
    } finally {
      setLoading(false);
    }
  }

  if (registeredEmail) {
    return (
      <div className="mx-auto max-w-md card text-center">
        <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
        <h1 className="mt-4 text-2xl font-bold text-slate-900">Verify your email</h1>
        <p className="mt-2 text-sm text-slate-600">
          We registered <strong>{registeredEmail}</strong> and sent a verification link. In local development without
          SMTP configured, check your backend console logs for the verification URL.
        </p>
        <div className="mt-6 flex flex-col gap-2">
          <Link to="/login" className="btn-primary w-full justify-center">
            Continue to Sign In
          </Link>
          <Link to="/verify-email" className="btn-secondary w-full justify-center">
            Enter Verification Token Manually
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-md card">
      <div className="mb-6 flex items-center gap-3">
        <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600">
          <UserPlus className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-xl font-bold text-slate-900">Create your merchant account</h1>
          <p className="text-xs text-slate-500">Protected with Argon2id password hashing</p>
        </div>
      </div>

      {error && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="mb-1 block text-sm font-medium text-slate-700">Full Name</label>
          <input
            className="input-field"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Aarav Sharma"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-slate-700">Email Address</label>
          <input
            type="email"
            className="input-field"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="merchant@example.com"
          />
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Mobile (Optional)</label>
            <input
              className="input-field"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="9876543210"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Business Name (Optional)</label>
            <input
              className="input-field"
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
              placeholder="Sharma Store"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-slate-700">Password</label>
          <input
            type="password"
            className="input-field"
            required
            minLength={12}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimum 12 chars (A-z, 0-9, symbol)"
          />
          <p className="mt-1 text-xs text-slate-500">
            Must be 12+ characters with uppercase, lowercase, digit, and special character.
          </p>
        </div>

        <button type="submit" disabled={loading} className="btn-primary w-full justify-center">
          {loading ? "Creating account..." : "Register Account"}
        </button>
      </form>

      <p className="mt-5 text-center text-sm text-slate-600">
        Already have an account?{" "}
        <Link to="/login" className="font-semibold text-indigo-600 hover:underline">
          Sign in
        </Link>
      </p>
    </div>
  );
}
