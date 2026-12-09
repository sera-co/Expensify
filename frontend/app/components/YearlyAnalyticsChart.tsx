'use client';

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { MonthlyTotalsResponse } from '../lib/api';

interface YearlyAnalyticsChartProps {
  data: MonthlyTotalsResponse | null;
}

const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const currency = (amount: number) => `₹${amount.toFixed(2)}`;

export default function YearlyAnalyticsChart({ data }: YearlyAnalyticsChartProps) {
  if (!data || data.total === 0) {
    return <p className="flex h-80 items-center justify-center text-gray-500">No data yet</p>;
  }

  const chartData = data.months.map((month) => ({
    ...month,
    label: monthNames[month.month - 1],
  }));

  return (
    <div className="glass-card rounded-2xl p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h3 className="font-semibold text-gray-800">{data.year} monthly spending</h3>
        <span className="text-xl font-bold text-red-600">{currency(data.total)}</span>
      </div>
      <div className="h-80 w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="label" />
            <YAxis width={64} tickFormatter={(value: number) => `₹${value}`} />
            <Tooltip formatter={(value) => currency(Number(value || 0))} />
            <Bar dataKey="total" name="Spending" fill="#6366f1" radius={[6, 6, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
