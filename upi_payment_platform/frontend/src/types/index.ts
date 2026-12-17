export type UserRole = "customer" | "support" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone?: string | null;
  business_name?: string | null;
  role: UserRole;
  is_active: boolean;
  is_email_verified: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface PaymentEvent {
  id: string;
  provider_event_id: string;
  event_type: string;
  source: string;
  payload_summary: Record<string, unknown>;
  received_at: string;
}

export interface Refund {
  id: string;
  payment_id: string;
  initiated_by_user_id: string;
  provider_refund_id?: string | null;
  amount_paise: number;
  reason: string;
  status: string;
  failure_reason?: string | null;
  created_at: string;
  updated_at: string;
}

export interface Payment {
  id: string;
  user_id: string;
  amount_paise: number;
  refunded_paise: number;
  currency: string;
  description: string;
  customer_name?: string | null;
  customer_email?: string | null;
  customer_phone?: string | null;
  upi_only: boolean;
  provider: string;
  provider_link_id?: string | null;
  provider_payment_id?: string | null;
  provider_qr_id?: string | null;
  provider_reference: string;
  payment_url?: string | null;
  qr_image_url?: string | null;
  status: string;
  failure_reason?: string | null;
  expires_at?: string | null;
  paid_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaymentDetail extends Payment {
  events: PaymentEvent[];
  refunds: Refund[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface DailyVolumePoint {
  date: string;
  total_count: number;
  paid_count: number;
  paid_amount_paise: number;
}

export interface DashboardStats {
  total_users: number;
  active_users: number;
  verified_users: number;
  total_payments: number;
  paid_payments: number;
  pending_payments: number;
  failed_payments: number;
  expired_payments: number;
  refunded_payments: number;
  gross_collected_paise: number;
  total_refunded_paise: number;
  net_collected_paise: number;
  daily_volume: DailyVolumePoint[];
  recent_payments: Payment[];
}

export interface AdminUser extends User {
  failed_login_attempts: number;
  locked_until?: string | null;
}

export interface AuditLog {
  id: string;
  actor_user_id?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  ip_address?: string | null;
  request_id?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}
