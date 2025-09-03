"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import FormField from "@/components/FormField";
import Button from "@/components/Button";
import { authApi } from "@/lib/api";

export default function SignupPage() {
  const router = useRouter();
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [pass, setPass] = useState("");
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setLoading(true);
    try {
      await authApi.registerCompany({
        company_name: company,
        email,
        password: pass,
      });
      router.push("/dashboard");
    } catch (error: any) {
      setErr(error.message || "Failed to register");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={onSubmit}>
      <h2>Create Company</h2>
      <FormField
        label="Company name"
        value={company}
        onChange={setCompany}
        placeholder="Acme Inc"
      />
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
        {loading ? "Creating..." : "Create & Continue"}
      </Button>
    </form>
  );
}
