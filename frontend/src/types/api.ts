export type SplitType = "equal" | "exact" | "percentage";
export type GroupRole = "owner" | "co_admin" | "member";

export interface User {
  id: string;
  name: string;
  email: string;
  upi_id: string | null;
  is_discoverable: boolean;
  created_at: string;
}

export interface UserSearchResult {
  id: string;
  name: string;
  email: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface GroupSummary {
  id: string;
  name: string;
  description: string | null;
  join_code: string;
  my_role: GroupRole;
  created_by: string;
  created_at: string;
  member_count: number;
  unread_activity_count: number;
  my_net_balance_paise: number;
}

export interface GroupActivity {
  id: string;
  group_id: string;
  event_type: string;
  message: string;
  created_at: string;
  is_unread: boolean;
}

export interface GroupMember {
  user_id: string;
  name: string;
  email: string;
  upi_id: string | null;
  role: GroupRole;
  joined_at: string;
}

export interface GroupPendingInvite {
  id: string;
  group_id: string;
  invitee_id: string;
  invitee_name: string;
  invitee_email: string;
  invited_by: string;
  invited_by_name: string;
  message: string | null;
  status: string;
  created_at: string;
}

export interface IncomingGroupInvite {
  id: string;
  group_id: string;
  group_name: string;
  group_description: string | null;
  invited_by: string;
  inviter_name: string;
  inviter_email: string;
  member_count: number;
  message: string | null;
  created_at: string;
}

export interface GroupJoinRequest {
  id: string;
  group_id: string;
  requester_id: string;
  requester_name: string;
  requester_email: string;
  message: string | null;
  status: string;
  created_at: string;
}

export interface OutgoingJoinRequest {
  id: string;
  group_id: string;
  group_name: string;
  group_description: string | null;
  member_count: number;
  message: string | null;
  status: string;
  created_at: string;
}

export interface GroupLookup {
  group_id: string;
  name: string;
  description: string | null;
  member_count: number;
  already_member: boolean;
  has_pending_request: boolean;
  has_pending_invite: boolean;
}

export interface GroupDetail {
  id: string;
  name: string;
  description: string | null;
  join_code: string;
  my_role: GroupRole;
  created_by: string;
  created_at: string;
  unread_activity_count: number;
  members: GroupMember[];
  pending_invites: GroupPendingInvite[];
  pending_join_requests: GroupJoinRequest[];
}

export interface ExpenseSplit {
  user_id: string;
  user_name: string;
  amount_paise: number;
  percentage_bps: number | null;
}

export interface Expense {
  id: string;
  group_id: string;
  paid_by: string;
  paid_by_name: string;
  title: string;
  amount_paise: number;
  split_type: SplitType;
  is_locked?: boolean;
  lock_reason?: string | null;
  created_at: string;
  updated_at: string;
  splits: ExpenseSplit[];
}

export interface ExpenseSplitPayload {
  user_id: string;
  amount_paise?: number;
  percentage_bps?: number;
}

export interface ExpenseUpsertPayload {
  title: string;
  amount_paise: number;
  paid_by: string;
  split_type: SplitType;
  participant_ids?: string[];
  splits?: ExpenseSplitPayload[];
}

export interface MemberBalance {
  user_id: string;
  name: string;
  email: string;
  upi_id: string | null;
  net_balance_paise: number;
}

export interface SimplifiedTransfer {
  payer_id: string;
  payer_name: string;
  payee_id: string;
  payee_name: string;
  payee_upi_id: string | null;
  amount_paise: number;
}

export interface GroupBalances {
  group_id: string;
  balances: MemberBalance[];
  simplified_transfers: SimplifiedTransfer[];
}

export interface Settlement {
  id: string;
  group_id: string;
  payer_id: string;
  payer_name: string;
  payee_id: string;
  payee_name: string;
  amount_paise: number;
  created_at: string;
}
