export type TicketStatus = 'open' | 'in_progress' | 'resolved' | 'closed'
export type Priority = 'low' | 'medium' | 'high' | 'urgent'
export type StatusFilter = TicketStatus | 'all'
export type PriorityFilter = Priority | 'all'
export type SortOrder = 'newest' | 'oldest' | 'priority'

export type Ticket = {
  id: number
  title: string
  description: string
  requester_name: string
  requester_email: string | null
  requester_phone: string | null
  sms_consent: boolean
  priority: Priority
  status: TicketStatus
  created_at: string
}

export type TicketQuery = {
  searchQuery: string
  statusFilter: StatusFilter
  priorityFilter: PriorityFilter
  sortOrder: SortOrder
}

const priorityRank: Record<Priority, number> = {
  urgent: 4,
  high: 3,
  medium: 2,
  low: 1,
}

export function filterAndSortTickets(
  tickets: Ticket[],
  options: TicketQuery,
): Ticket[] {
  const query = options.searchQuery.trim().toLowerCase()

  const filtered = tickets.filter((ticket) => {
    const matchesSearch =
      query.length === 0 ||
      String(ticket.id).includes(query) ||
      ticket.title.toLowerCase().includes(query) ||
      ticket.description.toLowerCase().includes(query) ||
      ticket.requester_name.toLowerCase().includes(query)

    const matchesStatus =
      options.statusFilter === 'all' ||
      ticket.status === options.statusFilter

    const matchesPriority =
      options.priorityFilter === 'all' ||
      ticket.priority === options.priorityFilter

    return matchesSearch && matchesStatus && matchesPriority
  })

  return filtered.sort((a, b) => {
    const aTime = new Date(a.created_at).getTime()
    const bTime = new Date(b.created_at).getTime()

    if (options.sortOrder === 'oldest') {
      return aTime - bTime
    }

    if (options.sortOrder === 'priority') {
      return (
        priorityRank[b.priority] - priorityRank[a.priority] ||
        bTime - aTime
      )
    }

    return bTime - aTime
  })
}

export function getTotalPages(
  totalTickets: number,
  ticketsPerPage: number,
): number {
  if (ticketsPerPage <= 0) {
    throw new Error('Tickets per page must be greater than zero.')
  }

  return Math.max(1, Math.ceil(totalTickets / ticketsPerPage))
}

export function paginateTickets(
  tickets: Ticket[],
  currentPage: number,
  ticketsPerPage: number,
): Ticket[] {
  if (ticketsPerPage <= 0) {
    throw new Error('Tickets per page must be greater than zero.')
  }

  const safePage = Math.max(
    1,
    Math.min(Math.floor(currentPage), getTotalPages(tickets.length, ticketsPerPage)),
  )

  return tickets.slice(
    (safePage - 1) * ticketsPerPage,
    safePage * ticketsPerPage,
  )
}

