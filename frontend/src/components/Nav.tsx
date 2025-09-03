"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearSession, getSession } from "@/lib/auth";

export default function Nav() {
  const pathname = usePathname();
  const router = useRouter();
  const session = getSession();

  return (
    <nav
      style={{
        display: "flex",
        gap: 12,
        padding: 16,
        borderBottom: "1px solid #eee",
      }}
    >
      <Link href="/">Home</Link>
      <Link href="/signup" className={pathname === "/signup" ? "active" : ""}>
        Signup
      </Link>
      <Link href="/login" className={pathname === "/login" ? "active" : ""}>
        Login
      </Link>
      <Link href="/join" className={pathname === "/join" ? "active" : ""}>
        Join
      </Link>
      <Link
        href="/dashboard"
        className={pathname === "/dashboard" ? "active" : ""}
      >
        Dashboard
      </Link>
      <div style={{ flex: 1 }} />
      {session ? (
        <button
          onClick={() => {
            clearSession();
            router.push("/login");
          }}
          style={{
            border: "none",
            background: "transparent",
            cursor: "pointer",
            color: "#c00",
          }}
        >
          Logout
        </button>
      ) : null}
    </nav>
  );
}
