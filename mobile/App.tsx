
import { useEffect, useMemo, useState } from 'react'
import {
  ActivityIndicator,
  Alert,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native'

import {
  filterAndSortTickets,
  getTotalPages,
  paginateTickets,
} from './ticketUtils'

import type {
  Priority,
  PriorityFilter,
  SortOrder,
  StatusFilter,
  Ticket,
  TicketStatus,
} from './ticketUtils'

const API_URL =
  process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000'

type HealthStatus = 'checking' | 'online' | 'offline'

type AuthUser = {
  id: number
  full_name: string
  email: string
  created_at: string
  role: 'staff' | 'admin'
}

type AdminUser = {
  id: number
  full_name: string
  email: string
  role: 'staff' | 'admin'
  created_at: string
}

type AuthMode = 'login' | 'register'

type TokenResponse = {
  access_token: string
  token_type: string
}

const AUTH_TOKEN_KEY = 'servicepilot_access_token'

function readSessionToken(): string {
  try {
    if (typeof sessionStorage === 'undefined') return ''
    return sessionStorage.getItem(AUTH_TOKEN_KEY) ?? ''
  } catch {
    return ''
  }
}

function saveSessionToken(token: string): void {
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem(AUTH_TOKEN_KEY, token)
    }
  } catch {
    // Session storage may be unavailable.
  }
}

function clearSessionToken(): void {
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.removeItem(AUTH_TOKEN_KEY)
    }
  } catch {
    // Session storage may be unavailable.
  }
}

const TICKETS_PER_PAGE = 5

const PRIORITIES: Priority[] = [
  'low',
  'medium',
  'high',
  'urgent',
]

const STATUSES: TicketStatus[] = [
  'open',
  'in_progress',
  'resolved',
  'closed',
]

function statusLabel(status: TicketStatus): string {
  switch (status) {
    case 'open':
      return 'Open'
    case 'in_progress':
      return 'In Progress'
    case 'resolved':
      return 'Resolved'
    case 'closed':
      return 'Closed'
  }
}

function priorityLabel(priority: Priority): string {
  return priority.charAt(0).toUpperCase() + priority.slice(1)
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json()

    if (typeof body.detail === 'string') {
      return body.detail
    }

    return `Request failed (${response.status}).`
  } catch {
    return `Request failed (${response.status}).`
  }
}

export default function App() {
  const [authToken, setAuthToken] = useState<string>(readSessionToken)
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null)
  const [adminUsers, setAdminUsers] = useState<AdminUser[]>([])
  const [loadingAdminUsers, setLoadingAdminUsers] = useState(false)
  const [adminUsersError, setAdminUsersError] = useState('')
  const [authMode, setAuthMode] = useState<AuthMode>('login')
  const [recoveryMode, setRecoveryMode] = useState<'none' | 'forgot' | 'reset'>('none')
  const [passwordResetToken, setPasswordResetToken] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmNewPassword, setConfirmNewPassword] = useState('')
  const [recoveryBusy, setRecoveryBusy] = useState(false)
  const [recoveryError, setRecoveryError] = useState('')
  const [recoveryMessage, setRecoveryMessage] = useState('')
  const [resetLink, setResetLink] = useState('')
  const [authFullName, setAuthFullName] = useState('')
  const [authEmail, setAuthEmail] = useState('')
  const [authPassword, setAuthPassword] = useState('')
  const [authBusy, setAuthBusy] = useState(false)
  const [authError, setAuthError] = useState('')
  const [health, setHealth] = useState<HealthStatus>('checking')
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [loadingTickets, setLoadingTickets] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [updatingTicketId, setUpdatingTicketId] =
    useState<number | null>(null)

  const [ticketError, setTicketError] = useState('')
  const [formMessage, setFormMessage] = useState('')

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [requesterName, setRequesterName] = useState('')
  const [requesterEmail, setRequesterEmail] = useState('')
  const [requesterPhone, setRequesterPhone] = useState('')
  const [smsConsent, setSmsConsent] = useState(false)
  const [priority, setPriority] = useState<Priority>('medium')

  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] =
    useState<StatusFilter>('all')
  const [priorityFilter, setPriorityFilter] =
    useState<PriorityFilter>('all')
  const [sortOrder, setSortOrder] =
    useState<SortOrder>('newest')
  const [currentPage, setCurrentPage] = useState(1)

  async function authenticate() {
    setAuthBusy(true)
    setAuthError('')

    try {
      const registering = authMode === 'register'
      const endpoint = registering ? '/auth/register' : '/auth/login'

      const payload = registering
        ? {
            full_name: authFullName.trim(),
            email: authEmail.trim(),
            password: authPassword,
          }
        : {
            email: authEmail.trim(),
            password: authPassword,
          }

      if (registering && authFullName.trim().length < 2) {
        throw new Error('Please enter your full name.')
      }

      if (!authEmail.trim()) {
        throw new Error('Please enter your email address.')
      }

      if (authPassword.length < 12) {
        throw new Error('Your password must be at least 12 characters.')
      }

      const response = await fetch(`${API_URL}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })

      if (!response.ok) {
        throw new Error(await readError(response))
      }

      if (registering) {
        setAuthMode('login')
        setAuthPassword('')
        setAuthError('')
        setFormMessage('Account created. Please sign in.')
        return
      }

      const result: TokenResponse = await response.json()
      saveSessionToken(result.access_token)
      setAuthToken(result.access_token)
      setAuthPassword('')
      setFormMessage('')
    } catch (error) {
      setAuthError(
        error instanceof Error ? error.message : 'Authentication failed.',
      )
    } finally {
      setAuthBusy(false)
    }
  }

 async function requestPasswordReset() {
  setRecoveryBusy(true)
  setRecoveryError('')
  setRecoveryMessage('')
  setResetLink('')

  try {
    if (!authEmail.trim()) {
      throw new Error('Please enter your email address.')
    }

    const response = await fetch(`${API_URL}/auth/forgot-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: authEmail.trim().toLowerCase(),
      }),
    })

    if (!response.ok) {
      throw new Error(await readError(response))
    }

    const data = await response.json()

    setRecoveryMessage(data.message)
    setResetLink(data.reset_url ?? '')

  } catch (error) {
    setRecoveryError(
      error instanceof Error
        ? error.message
        : 'Could not request a password reset.'
    )
  } finally {
    setRecoveryBusy(false)
  }
}
  async function resetPassword() {
    setRecoveryBusy(true)
    setRecoveryError('')
    setRecoveryMessage('')
    try {
      if (!passwordResetToken) throw new Error('The reset link is missing its token. Please request a new link.')
      if (newPassword.length < 12) throw new Error('Your new password must be at least 12 characters.')
      if (newPassword !== confirmNewPassword) throw new Error('The passwords do not match.')
      const response = await fetch(`${API_URL}/auth/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: passwordResetToken, new_password: newPassword }),
      })
      if (!response.ok) throw new Error(await readError(response))
      setRecoveryMode('none')
      setAuthMode('login')
      setAuthPassword('')
      setNewPassword('')
      setConfirmNewPassword('')
      setPasswordResetToken('')
      setAuthError('')
      setFormMessage('Password reset successfully. Please sign in with your new password.')
      if (typeof window !== 'undefined') {
        window.history.replaceState({}, document.title, window.location.pathname)
      }
    } catch (error) {
      setRecoveryError(error instanceof Error ? error.message : 'Could not reset your password.')
    } finally {
      setRecoveryBusy(false)
    }
  }

  function returnToSignIn() {
    setRecoveryMode('none')
    setAuthMode('login')
    setRecoveryError('')
    setRecoveryMessage('')
    setNewPassword('')
    setConfirmNewPassword('')
  }

  async function loadCurrentUser(token: string) {
    try {
      const response = await fetch(`${API_URL}/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
      })

      if (!response.ok) {
        throw new Error('Your session has expired. Please sign in again.')
      }

      const user: AuthUser = await response.json()
      setCurrentUser(user)
      setAuthError('')
      return true
    } catch (error) {
      clearSessionToken()
      setAuthToken('')
      setCurrentUser(null)
      setTickets([])
      setAuthError(
        error instanceof Error ? error.message : 'Please sign in again.',
      )
      return false
    }
  }

  function logout() {
    clearSessionToken()
    setAuthToken('')
    setCurrentUser(null)
    setAdminUsers([])
    setAdminUsersError('')
    setTickets([])
    setAuthPassword('')
    setAuthError('')
    setTicketError('')
    setFormMessage('')
  }


  async function loadAdminUsers() {
    if (!authToken || currentUser?.role !== 'admin') return

    setLoadingAdminUsers(true)
    setAdminUsersError('')

    try {
      const response = await fetch(`${API_URL}/admin/users`, {
        headers: { Authorization: `Bearer ${authToken}` },
      })

      if (!response.ok) {
        throw new Error(await readError(response))
      }

      const result: unknown = await response.json()
      if (!Array.isArray(result)) {
        throw new Error('Unexpected response from the admin users endpoint.')
      }

      setAdminUsers(result as AdminUser[])
    } catch (error) {
      setAdminUsersError(
        error instanceof Error ? error.message : 'Could not load users.',
      )
    } finally {
      setLoadingAdminUsers(false)
    }
  }

  async function checkHealth() {
    setHealth('checking')

    try {
      const response = await fetch(`${API_URL}/health`)
      const result: { status?: string } = await response.json()

      setHealth(
        response.ok && result.status === 'ok' ? 'online' : 'offline',
      )
    } catch {
      setHealth('offline')
    }
  }

  async function loadTickets() {
    setLoadingTickets(true)
    setTicketError('')

    try {
      const response = await fetch(`${API_URL}/tickets`, {
        headers: { Authorization: `Bearer ${authToken}` },
      })

      if (!response.ok) {
        throw new Error(await readError(response))
      }

      const result: Ticket[] = await response.json()
      setTickets(result)
    } catch (error) {
      setTicketError(
        error instanceof Error
          ? error.message
          : 'Could not load tickets. Check that the API is running.',
      )
    } finally {
      setLoadingTickets(false)
    }
  }

  async function refreshDashboard() {
    await Promise.all([checkHealth(), loadTickets()])
  }

  useEffect(() => {
    if (typeof window === 'undefined') return
    const token = new URLSearchParams(window.location.search).get('reset_token')
    if (token) {
      setPasswordResetToken(token)
      setRecoveryMode('reset')
      setAuthMode('login')
      setAuthError('')
      setFormMessage('')
    }
  }, [])

  useEffect(() => {
    void checkHealth()

    if (!authToken) {
      setCurrentUser(null)
      setTickets([])
      return
    }

    void (async () => {
      const authenticated = await loadCurrentUser(authToken)

      if (authenticated) {
        await loadTickets()
      }
    })()
  }, [authToken])

  useEffect(() => {
    if (currentUser?.role === 'admin' && authToken) {
      void loadAdminUsers()
    } else {
      setAdminUsers([])
      setAdminUsersError('')
    }
  }, [currentUser?.role, authToken])

  const filteredTickets = useMemo(
    () =>
      filterAndSortTickets(tickets, {
        searchQuery,
        statusFilter,
        priorityFilter,
        sortOrder,
      }),
    [tickets, searchQuery, statusFilter, priorityFilter, sortOrder],
  )

  const totalPages = getTotalPages(
    filteredTickets.length,
    TICKETS_PER_PAGE,
  )

  const paginatedTickets = paginateTickets(
    filteredTickets,
    currentPage,
    TICKETS_PER_PAGE,
  )

  useEffect(() => {
    setCurrentPage(1)
  }, [searchQuery, statusFilter, priorityFilter, sortOrder])

  useEffect(() => {
    setCurrentPage((page) => Math.min(page, totalPages))
  }, [totalPages])

  const openCount = tickets.filter(
    (ticket) => ticket.status === 'open',
  ).length

  const inProgressCount = tickets.filter(
    (ticket) => ticket.status === 'in_progress',
  ).length

  const resolvedCount = tickets.filter(
    (ticket) => ticket.status === 'resolved',
  ).length

  const closedCount = tickets.filter(
    (ticket) => ticket.status === 'closed',
  ).length

  const urgentCount = tickets.filter(
    (ticket) => ticket.priority === 'urgent',
  ).length

  async function createTicket() {
    const cleanTitle = title.trim()
    const cleanDescription = description.trim()
    const cleanRequester = requesterName.trim()
    const cleanRequesterEmail = requesterEmail.trim().toLowerCase()
    const cleanRequesterPhone = requesterPhone.trim()

    if (!cleanTitle || !cleanDescription || !cleanRequester || !cleanRequesterEmail) {
      setFormMessage('Please complete all required fields.')
      return
    }

    if (cleanTitle.length < 3) {
      setFormMessage('The issue title must be at least 3 characters.')
      return
    }

    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    if (!emailPattern.test(cleanRequesterEmail)) {
      setFormMessage('Please enter a valid email address.')
      return
    }

    if (smsConsent && !cleanRequesterPhone) {
      setFormMessage('Please enter a mobile number to agree to SMS notifications.')
      return
    }

    setSubmitting(true)
    setFormMessage('')

    try {
      const response = await fetch(`${API_URL}/tickets`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${authToken}`,
        },
        body: JSON.stringify({
          title: cleanTitle,
          description: cleanDescription,
          requester_name: cleanRequester,
          requester_email: cleanRequesterEmail,
          requester_phone: cleanRequesterPhone || null,
          sms_consent: smsConsent,
          priority,
        }),
      })

      if (!response.ok) {
        throw new Error(await readError(response))
      }

      const createdTicket: Ticket = await response.json()

      setTickets((existing) => [
        createdTicket,
        ...existing.filter((ticket) => ticket.id !== createdTicket.id),
      ])

      setTitle('')
      setDescription('')
      setRequesterName('')
      setRequesterEmail('')
      setRequesterPhone('')
      setSmsConsent(false)
      setPriority('medium')
      setCurrentPage(1)
      setSearchQuery('')
      setStatusFilter('all')
      setPriorityFilter('all')
      setSortOrder('newest')
      setFormMessage(`Ticket #${createdTicket.id} created successfully.`)
    } catch (error) {
      setFormMessage(
        error instanceof Error
          ? error.message
          : 'Could not create the ticket. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  async function updateTicketStatus(
    ticketId: number,
    nextStatus: TicketStatus,
  ) {
    setUpdatingTicketId(ticketId)
    setTicketError('')

    try {
      const response = await fetch(
        `${API_URL}/tickets/${ticketId}/status`,
        {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${authToken}`,
          },
          body: JSON.stringify({ status: nextStatus }),
        },
      )

      if (!response.ok) {
        throw new Error(await readError(response))
      }

      const updatedTicket: Ticket = await response.json()

      setTickets((existing) =>
        existing.map((ticket) =>
          ticket.id === updatedTicket.id ? updatedTicket : ticket,
        ),
      )
    } catch (error) {
      setTicketError(
        error instanceof Error
          ? error.message
          : 'Could not update the ticket status.',
      )
    } finally {
      setUpdatingTicketId(null)
    }
  }

  if (!currentUser) {
    const recoveryTitle =
      recoveryMode === 'forgot' ? 'Forgot password?' :
      recoveryMode === 'reset' ? 'Reset your password' :
      authMode === 'login' ? 'Sign in' : 'Create account'

    return (
      <SafeAreaView style={styles.screen}>
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <View style={{ marginBottom: 24 }}>
            <Text style={styles.eyebrow}>SERVICEPILOT</Text>
            <Text style={styles.pageTitle}>IT Service Desk</Text>
            <Text style={styles.subtitle}>Sign in to manage and track IT support requests.</Text>
          </View>
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>{recoveryTitle}</Text>
            {recoveryMode === 'forgot' ? (
              <>
                <Text style={styles.cardDescription}>Enter your account email address. If an account exists, we will send you a password reset link.</Text>
                <Text style={styles.fieldLabel}>Email address</Text>
                <TextInput value={authEmail} onChangeText={setAuthEmail} placeholder="you@example.com" autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email" style={styles.input} editable={!recoveryBusy} />
                {recoveryError ? <Text style={styles.errorMessage}>{recoveryError}</Text> : null}
                {recoveryMessage ? <Text style={styles.successMessage}>{recoveryMessage}</Text> : null}
{resetLink ? (
  <View style={{ marginTop: 12 }}>
    <Text style={styles.fieldLabel}>Your local password-reset link</Text>
    <Text
      selectable
      onPress={() => {
        if (typeof window !== 'undefined') {
          window.location.href = resetLink
        }
      }}
      style={{
        color: '#2563eb',
        textDecorationLine: 'underline',
        fontSize: 13,
      }}
    >
      {resetLink}
    </Text>
    <Text style={{ color: '#64748b', fontSize: 12, marginTop: 6 }}>
      Open this link in your browser. It expires in 30 minutes.
    </Text>
  </View>
) : null}
                <Pressable style={[styles.primaryButton, recoveryBusy && styles.disabledButton]} disabled={recoveryBusy} onPress={() => void requestPasswordReset()} accessibilityRole="button">
                  {recoveryBusy ? <ActivityIndicator color="#ffffff" /> : <Text style={styles.primaryButtonText}>Send reset link</Text>}
                </Pressable>
              </>
            ) : recoveryMode === 'reset' ? (
              <>
                <Text style={styles.cardDescription}>Choose a new password for your ServicePilot account.</Text>
                <Text style={styles.fieldLabel}>New password</Text>
                <TextInput value={newPassword} onChangeText={setNewPassword} placeholder="At least 12 characters" secureTextEntry autoComplete="new-password" style={styles.input} editable={!recoveryBusy} />
                <Text style={styles.fieldLabel}>Confirm new password</Text>
                <TextInput value={confirmNewPassword} onChangeText={setConfirmNewPassword} placeholder="Enter your new password again" secureTextEntry autoComplete="new-password" style={styles.input} editable={!recoveryBusy} onSubmitEditing={() => void resetPassword()} returnKeyType="go" />
                {recoveryError ? <Text style={styles.errorMessage}>{recoveryError}</Text> : null}
                <Pressable style={[styles.primaryButton, recoveryBusy && styles.disabledButton]} disabled={recoveryBusy} onPress={() => void resetPassword()} accessibilityRole="button">
                  {recoveryBusy ? <ActivityIndicator color="#ffffff" /> : <Text style={styles.primaryButtonText}>Reset password</Text>}
                </Pressable>
              </>
            ) : (
              <>
                {authMode === 'register' ? (
                  <>
                    <Text style={styles.fieldLabel}>Full name</Text>
                    <TextInput value={authFullName} onChangeText={setAuthFullName} placeholder="Enter your full name" autoCapitalize="words" autoComplete="name" style={styles.input} editable={!authBusy} />
                  </>
                ) : null}
                <Text style={styles.fieldLabel}>Email address</Text>
                <TextInput value={authEmail} onChangeText={setAuthEmail} placeholder="you@example.com" autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email" style={styles.input} editable={!authBusy} />
                <Text style={styles.fieldLabel}>Password</Text>
                <TextInput value={authPassword} onChangeText={setAuthPassword} placeholder="At least 12 characters" secureTextEntry autoComplete={authMode === 'login' ? 'current-password' : 'new-password'} style={styles.input} editable={!authBusy} onSubmitEditing={() => void authenticate()} returnKeyType="go" />
                {authError ? <Text style={styles.errorMessage}>{authError}</Text> : null}
                {formMessage ? <Text style={styles.successMessage}>{formMessage}</Text> : null}
                <Pressable style={[styles.primaryButton, authBusy && styles.disabledButton]} disabled={authBusy} onPress={() => void authenticate()} accessibilityRole="button">
                  {authBusy ? <ActivityIndicator color="#ffffff" /> : <Text style={styles.primaryButtonText}>{authMode === 'login' ? 'Sign in' : 'Create account'}</Text>}
                </Pressable>
                {authMode === 'login' ? (
                  <Pressable style={{ marginTop: 12, alignItems: 'center', padding: 8 }} onPress={() => { setRecoveryMode('forgot'); setRecoveryError(''); setRecoveryMessage('') }} accessibilityRole="button">
                    <Text style={styles.textButtonLabel}>Forgot password?</Text>
                  </Pressable>
                ) : null}
                <Pressable style={{ marginTop: 12, alignItems: 'center', padding: 8 }} disabled={authBusy} onPress={() => { setAuthMode(authMode === 'login' ? 'register' : 'login'); setAuthError(''); setFormMessage('') }} accessibilityRole="button">
                  <Text style={styles.textButtonLabel}>{authMode === 'login' ? 'Need an account? Create one' : 'Already have an account? Sign in'}</Text>
                </Pressable>
                <Text style={{ marginTop: 16, color: '#64748b', fontSize: 12 }}>Your password must be at least 12 characters.</Text>
              </>
            )}
            {recoveryMode !== 'none' ? (
              <Pressable style={{ marginTop: 12, alignItems: 'center', padding: 8 }} disabled={recoveryBusy} onPress={returnToSignIn} accessibilityRole="button">
                <Text style={styles.textButtonLabel}>Back to sign in</Text>
              </Pressable>
            ) : null}
          </View>
        </ScrollView>
      </SafeAreaView>
    )
  }

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView
        contentContainerStyle={styles.container}
        keyboardShouldPersistTaps="handled"
      >
        <View style={styles.header}>
          <View style={styles.headerCopy}>
            <Text style={styles.eyebrow}>SERVICEPILOT</Text>
            <Text style={styles.pageTitle}>IT Service Desk</Text>
            <Text style={styles.subtitle}>
              Report IT problems and track support requests in one place.
            </Text>
          </View>

          <Pressable
            style={styles.refreshButton}
            onPress={() => void refreshDashboard()}
            accessibilityRole="button"
          >
            <Text style={styles.refreshButtonText}>Refresh</Text>
          </Pressable>
        </View>

        <View style={styles.card}>
          <Text style={styles.accountName}>{currentUser?.full_name}</Text>
          <Text style={styles.mutedText}>{currentUser?.email}</Text>
          <View style={styles.accountRow}>
            <Text style={styles.fieldLabel}>Account role</Text>
            <Text style={[
              styles.roleBadge,
              currentUser?.role === 'admin' ? styles.adminBadge : styles.staffBadge,
            ]}>
              {currentUser?.role === 'admin' ? 'ADMIN' : 'STAFF'}
            </Text>
          </View>
          <Pressable
            onPress={logout}
            style={styles.textButton}
            accessibilityRole="button"
          >
            <Text style={styles.textButtonLabel}>Sign out</Text>
          </Pressable>
        </View>

        {currentUser?.role === 'admin' ? (
          <View style={styles.card}>
            <View style={styles.adminHeader}>
              <Text style={styles.sectionTitle}>User management</Text>
              <Pressable
                onPress={() => void loadAdminUsers()}
                style={styles.textButton}
                accessibilityRole="button"
                disabled={loadingAdminUsers}
              >
                <Text style={styles.textButtonLabel}>
                  {loadingAdminUsers ? 'Loading...' : 'Refresh users'}
                </Text>
              </Pressable>
            </View>
            <Text style={styles.cardDescription}>
              Registered ServicePilot accounts and their assigned roles.
            </Text>
            {adminUsersError ? (
              <Text style={styles.errorMessage}>{adminUsersError}</Text>
            ) : null}
            {loadingAdminUsers && adminUsers.length === 0 ? (
              <ActivityIndicator color="#2563eb" />
            ) : null}
            {!loadingAdminUsers && !adminUsersError && adminUsers.length === 0 ? (
              <Text style={styles.mutedText}>No users found.</Text>
            ) : null}
            {adminUsers.map((user) => (
              <View key={user.id} style={styles.adminUserRow}>
                <View style={styles.adminUserDetails}>
                  <Text style={styles.adminUserName}>{user.full_name}</Text>
                  <Text style={styles.mutedText}>{user.email}</Text>
                  <Text style={styles.adminUserId}>User ID: {user.id}</Text>
                </View>
                <Text style={[
                  styles.roleBadge,
                  user.role === 'admin' ? styles.adminBadge : styles.staffBadge,
                ]}>
                  {user.role.toUpperCase()}
                </Text>
              </View>
            ))}
          </View>
        ) : null}

        <View style={styles.healthCard}>
          {health === 'checking' ? (
            <ActivityIndicator color="#2563eb" />
          ) : (
            <View
              style={[
                styles.healthDot,
                health === 'online'
                  ? styles.healthOnline
                  : styles.healthOffline,
              ]}
            />
          )}

          <View style={styles.healthCopy}>
            <Text style={styles.healthTitle}>
              {health === 'online'
                ? 'API is online'
                : health === 'checking'
                  ? 'Checking API connection'
                  : 'API connection failed'}
            </Text>
            <Text style={styles.mutedText}>
              {API_URL}
            </Text>
          </View>

          <Pressable
            onPress={() => void checkHealth()}
            style={styles.textButton}
            accessibilityRole="button"
          >
            <Text style={styles.textButtonLabel}>Check again</Text>
          </Pressable>
        </View>

        <Text style={styles.sectionTitle}>Dashboard overview</Text>

        <View style={styles.statsGrid}>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>Total tickets</Text>
            <Text style={styles.statNumber}>{tickets.length}</Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>Open</Text>
            <Text style={[styles.statNumber, styles.openText]}>
              {openCount}
            </Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>In progress</Text>
            <Text style={[styles.statNumber, styles.progressText]}>
              {inProgressCount}
            </Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>Resolved</Text>
            <Text style={[styles.statNumber, styles.closedText]}>
              {resolvedCount}
            </Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>Closed</Text>
            <Text style={[styles.statNumber, styles.closedText]}>
              {closedCount}
            </Text>
          </View>
          <View style={styles.statCard}>
            <Text style={styles.statLabel}>Urgent priority</Text>
            <Text style={[styles.statNumber, styles.urgentText]}>
              {urgentCount}
            </Text>
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Create a ticket</Text>
          <Text style={styles.cardDescription}>
            Fields marked with * are required.
          </Text>

          <Text style={styles.fieldLabel}>Issue title *</Text>
          <TextInput
            style={styles.input}
            value={title}
            onChangeText={setTitle}
            placeholder="e.g. Cannot access my email"
            maxLength={200}
            accessibilityLabel="Issue title"
          />

          <Text style={styles.fieldLabel}>Description *</Text>
          <TextInput
            style={[styles.input, styles.multilineInput]}
            value={description}
            onChangeText={setDescription}
            placeholder="Describe the problem and any error messages..."
            multiline
            textAlignVertical="top"
            maxLength={5000}
            accessibilityLabel="Issue description"
          />

          <Text style={styles.fieldLabel}>Requester name *</Text>
          <TextInput
            style={styles.input}
            value={requesterName}
            onChangeText={setRequesterName}
            placeholder="Your name"
            maxLength={120}
            accessibilityLabel="Requester name"
          />

          <Text style={styles.fieldLabel}>Email address *</Text>
          <TextInput
            style={styles.input}
            value={requesterEmail}
            onChangeText={setRequesterEmail}
            placeholder="you@example.com"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={254}
            accessibilityLabel="Requester email address"
          />

          <Text style={styles.fieldLabel}>Mobile number (optional)</Text>
          <TextInput
            style={styles.input}
            value={requesterPhone}
            onChangeText={setRequesterPhone}
            placeholder="Your mobile number"
            keyboardType="phone-pad"
            maxLength={30}
            accessibilityLabel="Requester mobile number"
          />

          <Pressable
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              marginTop: 14,
              marginBottom: 8,
            }}
            onPress={() => setSmsConsent((current) => !current)}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: smsConsent }}
            accessibilityLabel="Agree to SMS notifications"
          >
            <Text style={{ fontSize: 20, marginRight: 10 }}>
              {smsConsent ? '☑' : '☐'}
            </Text>
            <Text style={styles.cardDescription}>
              I agree to receive SMS updates about this ticket.
            </Text>
          </Pressable>

          <Text style={styles.fieldLabel}>Priority</Text>
          <View style={styles.chipRow}>
            {PRIORITIES.map((item) => (
              <ChoiceChip
                key={item}
                label={priorityLabel(item)}
                selected={priority === item}
                onPress={() => setPriority(item)}
              />
            ))}
          </View>

          {formMessage ? (
            <Text
              style={
                formMessage.includes('successfully')
                  ? styles.successMessage
                  : styles.errorMessage
              }
              accessibilityLiveRegion="polite"
            >
              {formMessage}
            </Text>
          ) : null}

          <Pressable
            style={[
              styles.primaryButton,
              submitting && styles.disabledButton,
            ]}
            disabled={submitting}
            onPress={() => void createTicket()}
            accessibilityRole="button"
          >
            {submitting ? (
              <ActivityIndicator color="#ffffff" />
            ) : (
              <Text style={styles.primaryButtonText}>Submit ticket</Text>
            )}
          </Pressable>
        </View>

        <View style={styles.ticketsHeader}>
          <View style={styles.headerCopy}>
            <Text style={styles.sectionTitle}>All tickets</Text>
            <Text style={styles.cardDescription}>
              {filteredTickets.length} matching ticket
              {filteredTickets.length === 1 ? '' : 's'} · Page {currentPage} of{' '}
              {totalPages}
            </Text>
          </View>

          <Pressable
            style={styles.textButton}
            onPress={() => void loadTickets()}
            accessibilityRole="button"
          >
            <Text style={styles.textButtonLabel}>Reload</Text>
          </Pressable>
        </View>

        <View style={styles.card}>
          <Text style={styles.fieldLabel}>Search tickets</Text>
          <TextInput
            style={styles.input}
            value={searchQuery}
            onChangeText={setSearchQuery}
            placeholder="Search ID, title, description, or requester..."
            accessibilityLabel="Search tickets"
          />

          <Text style={styles.fieldLabel}>Filter by status</Text>
          <View style={styles.chipRow}>
            <ChoiceChip
              label="All"
              selected={statusFilter === 'all'}
              onPress={() => setStatusFilter('all')}
            />
            {STATUSES.map((item) => (
              <ChoiceChip
                key={item}
                label={statusLabel(item)}
                selected={statusFilter === item}
                onPress={() => setStatusFilter(item)}
              />
            ))}
          </View>

          <Text style={styles.fieldLabel}>Filter by priority</Text>
          <View style={styles.chipRow}>
            <ChoiceChip
              label="All"
              selected={priorityFilter === 'all'}
              onPress={() => setPriorityFilter('all')}
            />
            {PRIORITIES.map((item) => (
              <ChoiceChip
                key={item}
                label={priorityLabel(item)}
                selected={priorityFilter === item}
                onPress={() => setPriorityFilter(item)}
              />
            ))}
          </View>

          <Text style={styles.fieldLabel}>Sort tickets</Text>
          <View style={styles.chipRow}>
            <ChoiceChip
              label="Newest"
              selected={sortOrder === 'newest'}
              onPress={() => setSortOrder('newest')}
            />
            <ChoiceChip
              label="Oldest"
              selected={sortOrder === 'oldest'}
              onPress={() => setSortOrder('oldest')}
            />
            <ChoiceChip
              label="Priority"
              selected={sortOrder === 'priority'}
              onPress={() => setSortOrder('priority')}
            />
          </View>
        </View>

        {ticketError ? (
          <View style={styles.errorBanner}>
            <Text style={styles.errorMessage}>{ticketError}</Text>
            <Pressable
              onPress={() => void loadTickets()}
              accessibilityRole="button"
            >
              <Text style={styles.textButtonLabel}>Try again</Text>
            </Pressable>
          </View>
        ) : null}

        {loadingTickets && tickets.length === 0 ? (
          <View style={styles.emptyCard}>
            <ActivityIndicator color="#2563eb" />
            <Text style={styles.mutedText}>Loading tickets...</Text>
          </View>
        ) : filteredTickets.length === 0 ? (
          <View style={styles.emptyCard}>
            <Text style={styles.emptyTitle}>No tickets found</Text>
            <Text style={styles.mutedText}>
              Try changing your search or filters, or create a new ticket.
            </Text>
          </View>
        ) : (
          <View style={styles.ticketList}>
            {paginatedTickets.map((ticket) => (
              <View key={ticket.id} style={styles.ticketCard}>
                <View style={styles.ticketTopRow}>
                  <Text style={styles.ticketId}>Ticket #{ticket.id}</Text>
                  <View
                    style={[
                      styles.badge,
                      ticket.priority === 'urgent'
                        ? styles.urgentBadge
                        : ticket.priority === 'high'
                          ? styles.highBadge
                          : styles.neutralBadge,
                    ]}
                  >
                    <Text style={styles.badgeText}>
                      {priorityLabel(ticket.priority)}
                    </Text>
                  </View>
                </View>

                <Text style={styles.ticketTitle}>{ticket.title}</Text>
                <Text style={styles.ticketDescription}>
                  {ticket.description}
                </Text>

                <Text style={styles.ticketMeta}>
                  Requester: {ticket.requester_name}
                </Text>
                <Text style={styles.ticketMeta}>
                  Created: {formatDate(ticket.created_at)}
                </Text>

                <View style={styles.ticketStatusRow}>
                  <Text style={styles.fieldLabel}>Status</Text>
                  <View
                    style={[
                      styles.badge,
                      ticket.status === 'closed'
                        ? styles.closedBadge
                        : ticket.status === 'in_progress'
                          ? styles.progressBadge
                          : styles.openBadge,
                    ]}
                  >
                    <Text style={styles.badgeText}>
                      {statusLabel(ticket.status)}
                    </Text>
                  </View>
                </View>

                <Text style={styles.fieldLabel}>Update status</Text>
                <View style={styles.chipRow}>
                  {STATUSES.map((nextStatus) => (
                    <ChoiceChip
                      key={nextStatus}
                      label={statusLabel(nextStatus)}
                      selected={ticket.status === nextStatus}
                      disabled={updatingTicketId === ticket.id}
                      onPress={() =>
                        void updateTicketStatus(ticket.id, nextStatus)
                      }
                    />
                  ))}
                </View>

                {updatingTicketId === ticket.id ? (
                  <ActivityIndicator
                    color="#2563eb"
                    style={styles.inlineLoader}
                  />
                ) : null}
              </View>
            ))}
          </View>
        )}

        <View style={styles.pagination}>
          <Pressable
            style={[
              styles.pageButton,
              currentPage <= 1 && styles.disabledButton,
            ]}
            disabled={currentPage <= 1}
            onPress={() => setCurrentPage((page) => page - 1)}
            accessibilityRole="button"
          >
            <Text style={styles.pageButtonText}>Previous</Text>
          </Pressable>

          <Text style={styles.pageIndicator}>
            {currentPage} / {totalPages}
          </Text>

          <Pressable
            style={[
              styles.pageButton,
              currentPage >= totalPages && styles.disabledButton,
            ]}
            disabled={currentPage >= totalPages}
            onPress={() => setCurrentPage((page) => page + 1)}
            accessibilityRole="button"
          >
            <Text style={styles.pageButtonText}>Next</Text>
          </Pressable>
        </View>

        <Text style={styles.footer}>
          ServicePilot · Local development environment
        </Text>
      </ScrollView>
    </SafeAreaView>
  )
}

function ChoiceChip({
  label,
  selected,
  disabled = false,
  onPress,
}: {
  label: string
  selected: boolean
  disabled?: boolean
  onPress: () => void
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityState={{ selected, disabled }}
      style={[
        styles.chip,
        selected && styles.selectedChip,
        disabled && styles.disabledChip,
      ]}
    >
      <Text
        style={[
          styles.chipText,
          selected && styles.selectedChipText,
        ]}
      >
        {label}
      </Text>
    </Pressable>
  )
}

function formatDate(value: string): string {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return value
  }

  return date.toLocaleString()
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    backgroundColor: '#f1f5f9',
  },
  container: {
    width: '100%',
    maxWidth: 1000,
    alignSelf: 'center',
    padding: 20,
    paddingBottom: 40,
    gap: 18,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
  },
  headerCopy: {
    flex: 1,
    gap: 5,
  },
  eyebrow: {
    color: '#2563eb',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.5,
  },
  pageTitle: {
    color: '#0f172a',
    fontSize: 30,
    fontWeight: '800',
  },
  subtitle: {
    color: '#475569',
    fontSize: 14,
    lineHeight: 21,
  },
  refreshButton: {
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: '#cbd5e1',
    borderRadius: 9,
    paddingHorizontal: 14,
    paddingVertical: 11,
  },
  refreshButtonText: {
    color: '#1e293b',
    fontWeight: '700',
  },
  accountName: {
    color: '#0f172a',
    fontSize: 18,
    fontWeight: '800',
  },
  accountRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  roleBadge: {
    overflow: 'hidden',
    borderRadius: 7,
    paddingHorizontal: 10,
    paddingVertical: 5,
    fontSize: 11,
    fontWeight: '800',
  },
  adminBadge: {
    backgroundColor: '#dbeafe',
    color: '#1d4ed8',
  },
  staffBadge: {
    backgroundColor: '#e2e8f0',
    color: '#334155',
  },
  adminHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 8,
  },
  adminUserRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    paddingVertical: 12,
    borderTopWidth: 1,
    borderTopColor: '#e2e8f0',
  },
  adminUserDetails: {
    flex: 1,
    gap: 3,
  },
  adminUserName: {
    color: '#0f172a',
    fontWeight: '700',
  },
  adminUserId: {
    color: '#64748b',
    fontSize: 12,
  },
  healthCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: '#ffffff',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: '#e2e8f0',
  },
  healthDot: {
    width: 11,
    height: 11,
    borderRadius: 6,
  },
  healthOnline: {
    backgroundColor: '#16a34a',
  },
  healthOffline: {
    backgroundColor: '#dc2626',
  },
  healthCopy: {
    flex: 1,
    gap: 3,
  },
  healthTitle: {
    color: '#0f172a',
    fontWeight: '700',
  },
  mutedText: {
    color: '#64748b',
    fontSize: 13,
    lineHeight: 19,
  },
  textButton: {
    padding: 5,
  },
  textButtonLabel: {
    color: '#2563eb',
    fontWeight: '700',
  },
  sectionTitle: {
    color: '#0f172a',
    fontSize: 20,
    fontWeight: '800',
  },
  statsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
  },
  statCard: {
    flexGrow: 1,
    flexBasis: 145,
    backgroundColor: '#ffffff',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: '#e2e8f0',
    gap: 8,
  },
  statLabel: {
    color: '#64748b',
    fontSize: 12,
    fontWeight: '600',
  },
  statNumber: {
    color: '#0f172a',
    fontSize: 28,
    fontWeight: '800',
  },
  openText: {
    color: '#2563eb',
  },
  progressText: {
    color: '#b45309',
  },
  closedText: {
    color: '#15803d',
  },
  urgentText: {
    color: '#dc2626',
  },
  card: {
    backgroundColor: '#ffffff',
    borderRadius: 14,
    padding: 18,
    borderWidth: 1,
    borderColor: '#e2e8f0',
    gap: 12,
  },
  cardDescription: {
    color: '#64748b',
    fontSize: 13,
    lineHeight: 19,
  },
  fieldLabel: {
    color: '#334155',
    fontSize: 13,
    fontWeight: '700',
  },
  input: {
    width: '100%',
    backgroundColor: '#ffffff',
    color: '#0f172a',
    borderWidth: 1,
    borderColor: '#cbd5e1',
    borderRadius: 9,
    paddingHorizontal: 12,
    paddingVertical: 11,
    fontSize: 14,
  },
  multilineInput: {
    minHeight: 100,
    textAlignVertical: 'top',
  },
  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  chip: {
    borderWidth: 1,
    borderColor: '#cbd5e1',
    backgroundColor: '#ffffff',
    borderRadius: 20,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  selectedChip: {
    backgroundColor: '#dbeafe',
    borderColor: '#2563eb',
  },
  disabledChip: {
    opacity: 0.5,
  },
  chipText: {
    color: '#475569',
    fontSize: 12,
    fontWeight: '600',
  },
  selectedChipText: {
    color: '#1d4ed8',
  },
  primaryButton: {
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 46,
    borderRadius: 9,
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: '#2563eb',
  },
  primaryButtonText: {
    color: '#ffffff',
    fontWeight: '800',
    fontSize: 14,
  },
  disabledButton: {
    opacity: 0.45,
  },
  successMessage: {
    color: '#15803d',
    fontSize: 13,
    fontWeight: '600',
  },
  errorMessage: {
    color: '#b91c1c',
    fontSize: 13,
    lineHeight: 19,
  },
  ticketsHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  errorBanner: {
    backgroundColor: '#fef2f2',
    borderColor: '#fecaca',
    borderWidth: 1,
    borderRadius: 10,
    padding: 14,
    gap: 8,
  },
  emptyCard: {
    alignItems: 'center',
    backgroundColor: '#ffffff',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#e2e8f0',
    padding: 28,
    gap: 10,
  },
  emptyTitle: {
    color: '#0f172a',
    fontWeight: '800',
    fontSize: 16,
  },
  ticketList: {
    gap: 12,
  },
  ticketCard: {
    backgroundColor: '#ffffff',
    borderRadius: 12,
    padding: 17,
    borderWidth: 1,
    borderColor: '#e2e8f0',
    gap: 10,
  },
  ticketTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 10,
  },
  ticketId: {
    color: '#2563eb',
    fontSize: 12,
    fontWeight: '800',
  },
  ticketTitle: {
    color: '#0f172a',
    fontSize: 18,
    fontWeight: '800',
  },
  ticketDescription: {
    color: '#475569',
    fontSize: 14,
    lineHeight: 21,
  },
  ticketMeta: {
    color: '#64748b',
    fontSize: 12,
  },
  badge: {
    alignSelf: 'flex-start',
    borderRadius: 20,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  badgeText: {
    fontSize: 11,
    fontWeight: '800',
    color: '#334155',
  },
  neutralBadge: {
    backgroundColor: '#f1f5f9',
  },
  urgentBadge: {
    backgroundColor: '#fee2e2',
  },
  highBadge: {
    backgroundColor: '#ffedd5',
  },
  openBadge: {
    backgroundColor: '#dbeafe',
  },
  progressBadge: {
    backgroundColor: '#fef3c7',
  },
  closedBadge: {
    backgroundColor: '#dcfce7',
  },
  ticketStatusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 10,
  },
  inlineLoader: {
    alignSelf: 'flex-start',
  },
  pagination: {
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 18,
  },
  pageButton: {
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: '#cbd5e1',
    borderRadius: 9,
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  pageButtonText: {
    color: '#1e293b',
    fontWeight: '700',
  },
  pageIndicator: {
    color: '#475569',
    fontSize: 13,
    fontWeight: '700',
  },
  footer: {
    textAlign: 'center',
    color: '#94a3b8',
    fontSize: 12,
    paddingTop: 8,
  },
})









