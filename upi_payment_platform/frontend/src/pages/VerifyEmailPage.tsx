import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, MailCheck, XCircle } from "lucide-react";
import { api, extractApiError } from "../api/client";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const initialToken = searchParams.get("token") || "";
  const [token, setToken] = useState(initialToken);
  const [status, setStatus] = useState<"idle" | "verifying" | "success" | "error">(
    initialToken ? "verifying" : "idle"
  );
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendMsg, setResendMsg] = useState("");

  async function submitVerification(tok: string) {
    setStatus("verifying");
    setMessage("");
    try {
      const res = await api.post<{ message: string }>("/auth/verify-email", { token: tok });
      setStatus("success");
      setMessage(res.data.message);
    } catch (err) {
      setStatus("error");
      setMessage(extractApiError(err, "Invalid or expired verification token."));
    }
  }

  useEffect(() => {
    if (initialToken) {
      submitVerification(initialToken);
    }
  }, [initialToken]);

  async function handleResend(e: React.FormEvent) {
    e.preventDefault();
    setResendMsg("");
    try {
      const res = await api.post<{ message: string }>("/auth/resend-verification", { email: resendEmail });
      setResendMsg(res.data.message);
    } catch (err) {
      setResendMsg(extractApiError(err));
    }
  }

  return (
    <div className="mx-auto max-w-md card">
      <div className="text-center">
        {status === "success" ? (
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
        ) : status === "error" ? (
          <XCircle className="mx-auto h-12 w-12 text-rose-600" />
        ) : (
          <MailCheck className="mx-auto h-12 w-12 text-indigo-600" />
        )}
        <h1 className="mt-4 text-xl font-bold text-slate-900">Email Verification</h1>
        {message && (
          <p className={`mt-2 text-sm ${status === "success" ? "text-emerald-700" : "text-rose-700"}`}>{message}</p>
        )}
      </div>

      {status === "success" ? (
        <Link to="/login" className="btn-primary mt-6 w-full justify-center">
          Proceed to Login
        </Link>
      ) : (
        <div className="mt-6 space-y-6">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitVerification(token);
            }}
            className="space-y-3"
          >
            <label className="block text-sm font-medium text-slate-700">Verification Token</label>
            <input
              className="input-field"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste token from verification link"
              required
            />
            <button type="submit" disabled={status === "verifying"} className="btn-primary w-full justify-center">
              {status === "verifying" ? "Verifying..." : "Verify Email"}
            </button>
          </form>

          <form onSubmit={handleResend} className="space-y-3 border-t border-slate-200 pt-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Need a new link?</p>
            <input
              type="email"
              className="input-field"
              value={resendEmail}
              onChange={(e) => setResendEmail(e.target.value)}
              placeholder="Enter registered email"
              required
            />
            <button type="submit" className="btn-secondary w-full justify-center">
              Resend Verification Email
            </button>
            {resendMsg && <p className="text-xs text-slate-600">{resendMsg}</p>}
          </form>
        </div>
      )}
    </div>
  );
}
