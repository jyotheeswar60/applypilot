"use client";

import Link from "next/link";
import { useState } from "react";
import { Bot } from "lucide-react";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [stage, setStage] = useState<"request" | "confirm" | "done">("request");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const res = await api.requestPasswordReset(email);
      setMessage(res.message);
      if (res.reset_token) {
        setToken(res.reset_token);
      }
      setStage("confirm");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request reset.");
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const res = await api.confirmPasswordReset(token, newPassword);
      setMessage(res.message);
      setStage("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reset password.");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-white p-8 shadow-xl">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <Bot className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Reset Password</h1>
        </div>

        {error && <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}
        {message && <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{message}</div>}

        {stage === "request" && (
          <form onSubmit={handleRequest} className="space-y-4">
            <div>
              <label className="label-text" htmlFor="reset-email">Account Email</label>
              <input id="reset-email" type="email" required className="input-field" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <button type="submit" className="btn-primary w-full py-2.5">Request Reset Token</button>
          </form>
        )}

        {stage === "confirm" && (
          <form onSubmit={handleConfirm} className="space-y-4">
            <div>
              <label className="label-text" htmlFor="reset-token">Reset Token</label>
              <input id="reset-token" required className="input-field" value={token} onChange={(e) => setToken(e.target.value)} />
            </div>
            <div>
              <label className="label-text" htmlFor="new-password">New Password</label>
              <input id="new-password" type="password" required minLength={8} className="input-field" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
            </div>
            <button type="submit" className="btn-primary w-full py-2.5">Update Password</button>
          </form>
        )}

        {stage === "done" && (
          <Link href="/login" className="btn-primary w-full py-2.5">Back to Login</Link>
        )}

        <p className="mt-6 text-center text-sm text-slate-600">
          <Link href="/login" className="font-semibold text-indigo-600 hover:underline">Return to Sign in</Link>
        </p>
      </div>
    </div>
  );
}
