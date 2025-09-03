import Link from "next/link";

export default function Home() {
  return (
    <div>
      <h2>Welcome</h2>
      <p>Use the links below to test the flow:</p>
      <ul>
        <li>
          <Link href="/signup">Create Company (Signup)</Link>
        </li>
        <li>
          <Link href="/join">Join Existing Company</Link>
        </li>
        <li>
          <Link href="/login">Login</Link>
        </li>
        <li>
          <Link href="/dashboard">Dashboard</Link>
        </li>
      </ul>
    </div>
  );
}
