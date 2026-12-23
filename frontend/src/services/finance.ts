import { request } from './api'

export interface Scenario {
  principal: string
  annual_interest_rate: string
  tenure_months: number
  monthly_income: string | null
  existing_monthly_debt: string | null
  monthly_expenses: string | null
  processing_fee_percent: string
}

export interface Installment {
  installment: number
  opening_principal: string
  payment: string
  interest: string
  principal: string
  closing_principal: string
}

export interface Calculation {
  algorithm_version: string
  currency: 'INR'
  rounding_policy: string
  inputs: Scenario
  summary: {
    emi: string
    final_installment: string
    final_adjustment: string
    estimated_total_repayment: string
    estimated_total_interest: string
    scheduled_total_repayment: string
    scheduled_total_interest: string
    processing_fee: string
    net_disbursement: string
    scheduled_total_cost: string
  }
  affordability: {
    status: 'NOT_PROVIDED' | 'ZERO_INCOME_REVIEW' | 'WITHIN_DEMO_LIMITS' | 'OUTSIDE_DEMO_LIMITS'
    existing_dti_percent: string | null
    projected_dti_percent: string | null
    projected_dti_band: 'LOW' | 'MEDIUM' | 'HIGH' | null
    disposable_monthly_income: string | null
    annual_loan_to_income_ratio: string | null
    max_affordable_monthly_payment: string | null
    reasons: string[]
  }
  effective_cost: {
    convention: 'UPFRONT_DEDUCTED_MONTH_END_PAYMENTS'
    monthly_rate_percent: string
    annual_effective_rate_percent: string
    is_regulatory_apr: false
  }
  schedule: { items: Installment[]; page: number; page_size: number; total: number }
  remaining_principal: { after_installment: number; amount: string }
  input_source: 'SCENARIO' | 'SAVED_DRAFT' | 'FROZEN_SUBMISSION' | 'LEGACY_SUBMISSION_RECOMPUTED'
  loan_id: string | null
  loan_row_version: number | null
  product_version: number | null
  stored_at_submission: boolean
  assessment_available: false
  warnings: string[]
}

function query(page: number, paidInstallments: number) {
  return new URLSearchParams({ page: String(page), page_size: '20', paid_installments: String(paidInstallments) })
}

export function calculateScenario(body: Scenario, page = 1, paidInstallments = 0) {
  return request<Calculation>('POST', `/api/v1/loans/calculate-emi?${query(page, paidInstallments)}`, body, { authenticated: true })
}

export function getLoanCalculation(id: string, page = 1, paidInstallments = 0) {
  return request<Calculation>('GET', `/api/v1/loans/${encodeURIComponent(id)}/calculation?${query(page, paidInstallments)}`, undefined, { authenticated: true })
}
