"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import FormField from "@/components/FormField";
import Button from "@/components/Button";
import { authApi } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [pass, setPass] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setLoading(true);
    try {
      await authApi.login({ email, password: pass });
      router.push("/dashboard");
    } catch (error: any) {
      setErr(error.message || "Failed to login");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <h2>Login</h2>
      <FormField
        label="Email"
        value={email}
        onChange={setEmail}
        placeholder="you@acme.com"
      />
      <FormField
        label="Password"
        type="password"
        value={pass}
        onChange={setPass}
      />
      {err && <p style={{ color: "crimson" }}>{err}</p>}
      <Button type="submit" disabled={loading}>
        {loading ? "Logging in..." : "Login"}
      </Button>
    </form>
  );
}
