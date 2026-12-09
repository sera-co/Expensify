'use client';

import {
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CategoryBreakdownResponse, DailyTotalsResponse } from '../lib/api';

interface MonthlyAnalyticsChartsProps {
  categories: CategoryBreakdownResponse | null;
  dailyTotals: DailyTotalsResponse | null;
}

const chartColors = ['#3b82f6', '#8b5cf6', '#10b981', '#f97316', '#ec4899', '#06b6d4', '#64748b'];
const currency = (amount: number) => `₹${amount.toFixed(2)}`;

export default function MonthlyAnalyticsCharts({ categories, dailyTotals }: MonthlyAnalyticsChartsProps) {
  const hasMonthlyData = (categories?.total || 0) > 0;
  const hasDailyData = (dailyTotals?.total || 0) > 0;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
      <section className="glass-card rounded-2xl p-4 md:p-6">
        <h4 className="font-semibold text-gray-800 mb-4">Spending by category</h4>
        {!hasMonthlyData ? (
          <p className="flex h-64 items-center justify-center text-gray-500">No data yet</p>
        ) : (
          <>
            <div className="h-64 w-full min-w-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={categories?.categories || []} dataKey="total" nameKey="category" cx="50%" cy="50%" outerRadius="78%">
                    {(categories?.categories || []).map((category, index) => (
                      <Cell key={category.category} fill={chartColors[index % chartColors.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => currency(Number(value || 0))} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-2 justify-center text-xs">
              {categories?.categories.map((category, index) => (
                <span key={category.category} className="flex items-center gap-1.5 text-gray-600">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: chartColors[index % chartColors.length] }} />
                  {category.category} ({category.percentage.toFixed(1)}%)
                </span>
              ))}
            </div>
          </>
        )}
      </section>

      <section className="glass-card rounded-2xl p-4 md:p-6">
        <h4 className="font-semibold text-gray-800 mb-4">Daily spending</h4>
        {!hasDailyData ? (
          <p className="flex h-64 items-center justify-center text-gray-500">No data yet</p>
        ) : (
          <div className="h-64 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dailyTotals?.days || []} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <XAxis dataKey="date" tickFormatter={(value: string) => value.slice(-2)} minTickGap={16} />
                <YAxis width={64} tickFormatter={(value: number) => `₹${value}`} />
                <Tooltip
                  labelFormatter={(value) => `Date: ${String(value)}`}
                  formatter={(value) => currency(Number(value || 0))}
                />
                <Line type="monotone" dataKey="total" name="Spending" stroke="#3b82f6" strokeWidth={3} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
}
