import type {
  Expense,
  ExpenseUpsertPayload,
  GroupActivity,
  GroupBalances,
  GroupDetail,
  GroupJoinRequest,
  GroupLookup,
  GroupMember,
  GroupPendingInvite,
  GroupSummary,
  IncomingGroupInvite,
  OutgoingJoinRequest,
  Settlement,
  TokenResponse,
  User,
  UserSearchResult,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";
export const TOKEN_STORAGE_KEY = "expense_splitter_jwt";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail) && body.detail.length > 0) {
        const first = body.detail[0] as { msg?: string };
        if (first?.msg) message = first.msg;
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error bodies.
    }
    if (response.status === 401) {
      window.dispatchEvent(new Event("auth:unauthorized"));
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  register(payload: {
    name: string;
    email: string;
    password: string;
    upi_id?: string | null;
    is_discoverable?: boolean;
  }) {
    return request<User>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  login(payload: { email: string; password: string }) {
    return request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getMe() {
    return request<User>("/api/auth/me");
  },
  updateMe(payload: { name?: string; upi_id?: string | null; is_discoverable?: boolean }) {
    return request<User>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },
  searchUsers(q: string, groupId?: string) {
    const params = new URLSearchParams({ q });
    if (groupId) params.set("group_id", groupId);
    return request<UserSearchResult[]>(`/api/users/search?${params.toString()}`);
  },
  listGroups() {
    return request<GroupSummary[]>("/api/groups");
  },
  createGroup(payload: { name: string; description?: string | null }) {
    return request<GroupDetail>("/api/groups", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  getGroupDetail(groupId: string) {
    return request<GroupDetail>(`/api/groups/${groupId}`);
  },
  lookupGroupByCode(code: string) {
    const params = new URLSearchParams({ code });
    return request<GroupLookup>(`/api/groups/lookup?${params.toString()}`);
  },
  submitJoinRequest(payload: { join_code: string; message?: string | null }) {
    return request<GroupJoinRequest>("/api/groups/join-requests", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  listMyJoinRequests() {
    return request<OutgoingJoinRequest[]>("/api/join-requests");
  },
  cancelMyJoinRequest(requestId: string) {
    return request<void>(`/api/join-requests/${requestId}`, {
      method: "DELETE",
    });
  },
  regenerateJoinCode(groupId: string) {
    return request<{ join_code: string }>(`/api/groups/${groupId}/join-code/regenerate`, {
      method: "POST",
    });
  },
  updateMemberRole(groupId: string, userId: string, role: "co_admin" | "member") {
    return request<GroupMember>(`/api/groups/${groupId}/members/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  },
  transferOwnership(groupId: string, newOwnerId: string) {
    return request<GroupDetail>(`/api/groups/${groupId}/transfer-ownership`, {
      method: "POST",
      body: JSON.stringify({ new_owner_id: newOwnerId }),
    });
  },
  leaveGroup(groupId: string) {
    return request<{ status: string }>(`/api/groups/${groupId}/leave`, {
      method: "POST",
    });
  },
  listGroupActivities(groupId: string) {
    return request<GroupActivity[]>(`/api/groups/${groupId}/activities`);
  },
  markGroupActivitiesSeen(groupId: string) {
    return request<{ unread_count: number }>(`/api/groups/${groupId}/activities/mark-seen`, {
      method: "POST",
    });
  },
  sendGroupInvite(groupId: string, payload: { email: string; message?: string | null }) {
    return request<GroupPendingInvite>(`/api/groups/${groupId}/invites`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  cancelGroupInvite(groupId: string, inviteId: string) {
    return request<void>(`/api/groups/${groupId}/invites/${inviteId}`, {
      method: "DELETE",
    });
  },
  approveJoinRequest(groupId: string, requestId: string) {
    return request<GroupMember>(`/api/groups/${groupId}/join-requests/${requestId}/approve`, {
      method: "POST",
    });
  },
  rejectJoinRequest(groupId: string, requestId: string) {
    return request<{ status: string }>(`/api/groups/${groupId}/join-requests/${requestId}/reject`, {
      method: "POST",
    });
  },
  listIncomingInvites() {
    return request<IncomingGroupInvite[]>("/api/invites");
  },
  acceptInvite(inviteId: string) {
    return request<GroupDetail>(`/api/invites/${inviteId}/accept`, {
      method: "POST",
    });
  },
  declineInvite(inviteId: string) {
    return request<{ status: string }>(`/api/invites/${inviteId}/decline`, {
      method: "POST",
    });
  },
  listExpenses(groupId: string) {
    return request<Expense[]>(`/api/groups/${groupId}/expenses`);
  },
  createExpense(groupId: string, payload: ExpenseUpsertPayload) {
    return request<Expense>(`/api/groups/${groupId}/expenses`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  updateExpense(groupId: string, expenseId: string, payload: ExpenseUpsertPayload) {
    return request<Expense>(`/api/groups/${groupId}/expenses/${expenseId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },
  deleteExpense(groupId: string, expenseId: string) {
    return request<void>(`/api/groups/${groupId}/expenses/${expenseId}`, {
      method: "DELETE",
    });
  },
  getBalances(groupId: string) {
    return request<GroupBalances>(`/api/groups/${groupId}/balances`);
  },
  listSettlements(groupId: string) {
    return request<Settlement[]>(`/api/groups/${groupId}/settlements`);
  },
  recordSettlement(
    groupId: string,
    payload: { payer_id: string; payee_id: string; amount_paise: number },
  ) {
    return request<Settlement>(`/api/groups/${groupId}/settlements`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
  async downloadGroupCsv(groupId: string): Promise<void> {
    const token = getStoredToken();
    const response = await fetch(`${API_BASE}/api/groups/${groupId}/export.csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      throw new ApiError("Failed to export group CSV", response.status);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `expense-splitter-${groupId.slice(0, 8)}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};
