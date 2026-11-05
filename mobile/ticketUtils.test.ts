
import { describe, expect, it } from 'vitest'
import {
  filterAndSortTickets,
  getTotalPages,
  paginateTickets,
} from './ticketUtils'

import type { Ticket, TicketQuery } from './ticketUtils'

const tickets: Ticket[] = [
  {
    id: 1,
    title: 'Laptop issue',
    description: 'Laptop will not start',
    requester_name: 'Alex',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'low',
    status: 'open',
    created_at: '2026-10-18T09:00:00',
  },
  {
    id: 2,
    title: 'Email problem',
    description: 'Cannot send emails',
    requester_name: 'Faris',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'high',
    status: 'in_progress',
    created_at: '2026-10-19T10:00:00',
  },
  {
    id: 3,
    title: 'Internet outage',
    description: 'Network is not working',
    requester_name: 'Sam',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'urgent',
    status: 'open',
    created_at: '2026-10-20T11:00:00',
  },
  {
    id: 4,
    title: 'Printer problem',
    description: 'Printer needs attention',
    requester_name: 'Alex',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'medium',
    status: 'closed',
    created_at: '2026-10-17T08:00:00',
  },
  {
    id: 5,
    title: 'VPN connection',
    description: 'Unable to connect to VPN',
    requester_name: 'Faris',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'high',
    status: 'open',
    created_at: '2026-10-21T12:00:00',
  },
  {
    id: 6,
    title: 'Monitor issue',
    description: 'Screen is flickering',
    requester_name: 'Jordan',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'low',
    status: 'closed',
    created_at: '2026-10-16T07:00:00',
  },
  {
    id: 7,
    title: 'Security alert',
    description: 'Urgent access issue',
    requester_name: 'Sam',
    requester_email: null,
    requester_phone: null,
    sms_consent: false,
    priority: 'urgent',
    status: 'in_progress',
    created_at: '2026-10-21T13:00:00',
  },
]

const defaultQuery: TicketQuery = {
  searchQuery: '',
  statusFilter: 'all',
  priorityFilter: 'all',
  sortOrder: 'newest',
}

describe('ServicePilot ticket search', () => {
  it('returns all tickets when search is empty', () => {
    expect(filterAndSortTickets(tickets, defaultQuery)).toHaveLength(7)
  })

  it('searches titles without case sensitivity', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: 'EMAIL',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([2])
  })

  it('searches descriptions and requester names', () => {
    const descriptionResults = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: 'flickering',
    })

    const requesterResults = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: 'faris',
    })

    expect(descriptionResults.map((ticket) => ticket.id)).toEqual([6])
    expect(requesterResults.map((ticket) => ticket.id)).toEqual([5, 2])
  })

  it('searches ticket IDs and trims whitespace', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: ' 3 ',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([3])
  })
})

describe('ServicePilot ticket filters', () => {
  it('filters by status', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      statusFilter: 'closed',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([4, 6])
  })

  it('filters by priority', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      priorityFilter: 'urgent',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([7, 3])
  })

  it('combines search, status, and priority filters', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: 'sam',
      statusFilter: 'in_progress',
      priorityFilter: 'urgent',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([7])
  })

  it('returns no results when nothing matches', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      searchQuery: 'no matching ticket',
    })

    expect(result).toEqual([])
  })
})

describe('ServicePilot ticket sorting', () => {
  it('sorts newest first by default', () => {
    const result = filterAndSortTickets(tickets, defaultQuery)

    expect(result.map((ticket) => ticket.id)).toEqual([7, 5, 3, 2, 1, 4, 6])
  })

  it('sorts oldest first', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      sortOrder: 'oldest',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([6, 4, 1, 2, 3, 5, 7])
  })

  it('sorts by priority and then newest date', () => {
    const result = filterAndSortTickets(tickets, {
      ...defaultQuery,
      sortOrder: 'priority',
    })

    expect(result.map((ticket) => ticket.id)).toEqual([7, 3, 5, 2, 4, 1, 6])
  })

  it('does not change the original ticket array', () => {
    const originalIds = tickets.map((ticket) => ticket.id)

    filterAndSortTickets(tickets, {
      ...defaultQuery,
      sortOrder: 'oldest',
    })

    expect(tickets.map((ticket) => ticket.id)).toEqual(originalIds)
  })
})

describe('ServicePilot pagination', () => {
  it('calculates the number of pages', () => {
    expect(getTotalPages(7, 5)).toBe(2)
    expect(getTotalPages(10, 5)).toBe(2)
    expect(getTotalPages(11, 5)).toBe(3)
  })

  it('returns at least one page for zero tickets', () => {
    expect(getTotalPages(0, 5)).toBe(1)
  })

  it('returns the first five tickets on page one', () => {
    expect(paginateTickets(tickets, 1, 5).map((ticket) => ticket.id))
      .toEqual([1, 2, 3, 4, 5])
  })

  it('returns the remaining tickets on page two', () => {
    expect(paginateTickets(tickets, 2, 5).map((ticket) => ticket.id))
      .toEqual([6, 7])
  })

  it('clamps pages above the last page', () => {
    expect(paginateTickets(tickets, 99, 5).map((ticket) => ticket.id))
      .toEqual([6, 7])
  })

  it('clamps pages below one', () => {
    expect(paginateTickets(tickets, 0, 5).map((ticket) => ticket.id))
      .toEqual([1, 2, 3, 4, 5])
  })

  it('rejects invalid page sizes', () => {
    expect(() => paginateTickets(tickets, 1, 0)).toThrow()
    expect(() => getTotalPages(7, 0)).toThrow()
  })
})
