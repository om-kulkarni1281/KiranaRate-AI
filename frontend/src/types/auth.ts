export interface User {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthStatus {
  needs_setup: boolean;
  authenticated: boolean;
  user: User | null;
  csrf_token: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  environment: string;
  database: string;
  ai_provider: string;
  notification_provider: string;
  timestamp: string;
}
