export type Company = {
  id: number;
  name: string;
  join_code: string;
  created_at: string;
};

export type User = {
  id: number;
  email: string;
  role: "admin" | "member";
  company: number | null;
  created_at: string;
};

export type Tokens = {
  access: string;
  refresh: string;
};

export type Session = {
  user: User;
  company?: Company; // present on register/join; login may omit
  tokens: Tokens;
};

export type EmailLite = {
  id: number;
  subject: string;
  from: string;
  snippet: string;
  received_at: string;
};

export type DraftResponse = {
  draft_subject: string;
  draft_body: string;
};
