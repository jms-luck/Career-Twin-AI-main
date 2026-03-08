export interface User {
  id: string;
  email: string;
  name: string;
  age?: number;
  gender?: string;
  contact_info?: string;
  category?: "Student" | "Job Seeker";
  qualification?: string;
  academic_score?: string;
  study_year?: string;
  github_username?: string;
  leetcode_username?: string;
  atcoder_username?: string;
  codeforces_username?: string;
  codechef_username?: string;
}

export interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
  age: number;
  gender: string;
  contact_info: string;
  category: "Student" | "Job Seeker";
  qualification: string;
  academic_score: string;
  study_year: string;
  github_username: string;
  leetcode_username: string;
  atcoder_username: string;
  codeforces_username: string;
  codechef_username: string;
}

export interface UpdateProfilePayload {
  name?: string;
  age?: number;
  gender?: string;
  contact_info?: string;
  category?: "Student" | "Job Seeker";
  qualification?: string;
  academic_score?: string;
  study_year?: string;
  github_username?: string;
  leetcode_username?: string;
  atcoder_username?: string;
  codeforces_username?: string;
  codechef_username?: string;
}

export interface ResumeItem {
  id: number;
  filename: string;
  uploaded_at: string;
  file_path: string;
}

export interface CodingInsights {
  github?: {
    contribution_total_last_year?: number;
    public_repos?: number;
    total_stars?: number;
  } | null;
  leetcode?: {
    total_solved?: number;
    easy_solved?: number;
    medium_solved?: number;
    hard_solved?: number;
    ranking?: number;
  } | null;
  atcoder?: {
    rating?: number;
    problems_solved?: number;
  } | null;
  codeforces?: {
    rating?: number;
    problems_solved?: number;
    rank?: string;
  } | null;
  codechef?: {
    rating?: number;
    problems_solved?: number;
  } | null;
  placement_insights: string[];
  errors: string[];
}
