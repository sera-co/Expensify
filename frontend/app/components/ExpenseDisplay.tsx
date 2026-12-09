'use client';

import { useState, useEffect, useCallback } from 'react';
import {
  apiService,
  CategoryBreakdownResponse,
  DailyTotalsResponse,
  DailyExpenseResponse,
  WeeklyExpenseResponse,
  MonthlyExpenseResponse,
  MonthlyTotalsResponse,
  PeriodComparisonResponse,
  StoredExpense,
  ApiError,
} from '../lib/api';
import { Calendar, RefreshCw, BarChart3, PieChart, TrendingUp, TrendingDown, Eye, Pencil, Trash2, Check, X } from 'lucide-react';
import MonthlyAnalyticsCharts from './MonthlyAnalyticsCharts';
import YearlyAnalyticsChart from './YearlyAnalyticsChart';

type ViewMode = 'daily' | 'weekly' | 'monthly' | 'yearly';

const categoryColors: { [key: string]: string } = {
  'Food': 'from-orange-400 to-red-500',
  'Transport': 'from-blue-400 to-cyan-500',
  'Entertainment': 'from-purple-400 to-pink-500',
  'Shopping': 'from-green-400 to-teal-500',
  'Bills': 'from-gray-400 to-slate-500',
  'Healthcare': 'from-emerald-400 to-green-500',
  'Other': 'from-indigo-400 to-purple-500'
};

const categoryIcons: { [key: string]: string } = {
  'Food': '🍕',
  'Transport': '🚗',
  'Entertainment': '🎬',
  'Shopping': '🛍️',
  'Bills': '📊',
  'Healthcare': '🏥',
  'Other': '📦'
};

const categoryOptions = Object.keys(categoryColors);

export default function ExpenseDisplay() {
  const [viewMode, setViewMode] = useState<ViewMode>('daily');
  const [date, setDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [dailyData, setDailyData] = useState<DailyExpenseResponse | null>(null);
  const [weeklyData, setWeeklyData] = useState<WeeklyExpenseResponse | null>(null);
  const [monthlyData, setMonthlyData] = useState<MonthlyExpenseResponse | null>(null);
  const [categoryBreakdown, setCategoryBreakdown] = useState<CategoryBreakdownResponse | null>(null);
  const [dailyTotals, setDailyTotals] = useState<DailyTotalsResponse | null>(null);
  const [yearlyTotals, setYearlyTotals] = useState<MonthlyTotalsResponse | null>(null);
  const [comparison, setComparison] = useState<PeriodComparisonResponse | null>(null);
  const [analyticsError, setAnalyticsError] = useState('');
  const [year, setYear] = useState(new Date().getFullYear());
  const [yearInput, setYearInput] = useState(String(new Date().getFullYear()));
  const [loading, setLoading] = useState(false);

  // Edit state (daily view only)
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editCategory, setEditCategory] = useState('');
  const [editAmount, setEditAmount] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [saving, setSaving] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setAnalyticsError('');
    try {
      switch (viewMode) {
        case 'daily': {
          const [daily, dailyComparison] = await Promise.all([
            apiService.getDailyExpenses(date),
            apiService.getPeriodComparison('week', date),
          ]);
          setDailyData(daily);
          setComparison(dailyComparison);
          break;
        }
        case 'weekly': {
          const [weekly, weeklyComparison] = await Promise.all([
            apiService.getWeeklyExpenses(date),
            apiService.getPeriodComparison('week', date),
          ]);
          setWeeklyData(weekly);
          setComparison(weeklyComparison);
          break;
        }
        case 'monthly': {
          const month = date.slice(0, 7);
          const monthStart = `${month}-01`;
          const monthEnd = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0))
            .toISOString().slice(0, 10);
          const [monthly, categories, days, monthlyComparison] = await Promise.all([
            apiService.getMonthlyExpenses(date),
            apiService.getCategoryBreakdown(monthStart, monthEnd),
            apiService.getDailyTotals(month),
            apiService.getPeriodComparison('month', date),
          ]);
          setMonthlyData(monthly);
          setCategoryBreakdown(categories);
          setDailyTotals(days);
          setComparison(monthlyComparison);
          break;
        }
        case 'yearly': {
          const yearDate = `${year}-06-15`;
          const [totals, yearlyComparison] = await Promise.all([
            apiService.getMonthlyTotals(year),
            apiService.getPeriodComparison('year', yearDate),
          ]);
          setYearlyTotals(totals);
          setComparison(yearlyComparison);
          break;
        }
      }
    } catch (error) {
      console.error('Error fetching data:', error);
      if (error instanceof ApiError && error.status === 401) return;
      setAnalyticsError('Failed to load analytics. Please try again.');
    } finally {
      setLoading(false);
    }
  }, [date, viewMode, year]);

  useEffect(() => {
    setEditingId(null); // leave edit mode when the view or date changes
    void fetchData();
  }, [fetchData]);

  const refreshData = () => {
    fetchData();
  };

  const startEdit = (expense: StoredExpense) => {
    setEditingId(expense.id);
    setEditCategory(expense.category);
    setEditAmount(String(expense.amount));
    setEditDescription(expense.description || '');
  };

  const cancelEdit = () => setEditingId(null);

  const saveEdit = async (expense: StoredExpense) => {
    const amount = parseFloat(editAmount);
    if (!amount || amount <= 0) {
      alert('Please enter an amount greater than 0.');
      return;
    }
    setSaving(true);
    try {
      await apiService.updateExpense(expense.id, {
        category: editCategory,
        amount,
        description: editDescription.trim() || undefined,
        date: expense.date,
      });
      setEditingId(null);
      await fetchData();
    } catch (error) {
      console.error('Error updating expense:', error);
      if (error instanceof ApiError && error.status === 401) return;
      alert('Failed to update expense. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const deleteExpense = async (expense: StoredExpense) => {
    if (!window.confirm(`Delete this ${expense.category} expense of ₹${expense.amount.toFixed(2)}?`)) {
      return;
    }
    try {
      await apiService.deleteExpense(expense.id);
      await fetchData();
    } catch (error) {
      console.error('Error deleting expense:', error);
      if (error instanceof ApiError && error.status === 401) return;
      alert('Failed to delete expense. Please try again.');
    }
  };

  const getTotalColor = (total: number) => {
    if (total === 0) return 'text-gray-500';
    if (total < 50) return 'text-green-600';
    if (total < 200) return 'text-yellow-600';
    return 'text-red-600';
  };

  const renderDailyView = () => {
    if (!dailyData) return null;

    return (
      <div className="space-y-6">
        <div className="flex justify-between items-center">
          <h3 className="text-lg font-semibold text-gray-800">Daily Breakdown</h3>
          <span className={`text-3xl font-bold ${getTotalColor(dailyData.total)}`}>
            ₹{dailyData.total.toFixed(2)}
          </span>
        </div>

        {dailyData.expenses.length === 0 ? (
          <div className="text-center py-12">
            <div className="text-6xl mb-4">📊</div>
            <p className="text-gray-500 text-lg">No expenses for this date</p>
            <p className="text-gray-400 text-sm">Add your first expense to get started!</p>
          </div>
        ) : (
          <div className="space-y-4">
            {dailyData.expenses.map((expense) => (
              <div key={expense.id} className="glass-card rounded-2xl p-4 hover-lift">
                {editingId === expense.id ? (
                  <div className="space-y-3">
                    <div className="flex gap-3">
                      <select
                        value={editCategory}
                        onChange={(e) => setEditCategory(e.target.value)}
                        className="flex-1 px-3 py-2 bg-white/70 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                      >
                        {categoryOptions.map((c) => (
                          <option key={c} value={c}>{categoryIcons[c]} {c}</option>
                        ))}
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        value={editAmount}
                        onChange={(e) => setEditAmount(e.target.value)}
                        className="w-28 px-3 py-2 bg-white/70 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                        placeholder="Amount"
                      />
                    </div>
                    <input
                      type="text"
                      value={editDescription}
                      onChange={(e) => setEditDescription(e.target.value)}
                      className="w-full px-3 py-2 bg-white/70 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                      placeholder="Description (optional)"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        onClick={cancelEdit}
                        disabled={saving}
                        className="flex items-center gap-1 px-3 py-2 text-sm text-gray-600 bg-white/60 border border-gray-200 rounded-xl hover:bg-white/90 disabled:opacity-50"
                      >
                        <X className="w-4 h-4" /> Cancel
                      </button>
                      <button
                        onClick={() => saveEdit(expense)}
                        disabled={saving}
                        className="flex items-center gap-1 px-3 py-2 text-sm text-white bg-gradient-to-r from-blue-500 to-purple-600 rounded-xl hover:opacity-90 disabled:opacity-50"
                      >
                        <Check className="w-4 h-4" /> {saving ? 'Saving...' : 'Save'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className={`p-2 rounded-xl bg-gradient-to-r ${categoryColors[expense.category] || 'from-gray-400 to-slate-500'}`}>
                        <span className="text-white text-sm">{categoryIcons[expense.category] || '📦'}</span>
                      </div>
                      <div>
                        <div className="font-semibold text-gray-800">{expense.category}</div>
                        {expense.description && (
                          <div className="text-sm text-gray-600">{expense.description}</div>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-4">
                      <div className="text-right">
                        <div className="text-lg font-bold text-red-600">₹{expense.amount.toFixed(2)}</div>
                        <div className="text-xs text-gray-500">
                          {new Date(expense.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </div>
                      </div>
                      <div className="flex gap-1">
                        <button
                          onClick={() => startEdit(expense)}
                          title="Edit expense"
                          className="p-2 text-gray-500 hover:text-blue-600 hover:bg-white/70 rounded-xl transition-colors"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => deleteExpense(expense)}
                          title="Delete expense"
                          className="p-2 text-gray-500 hover:text-red-600 hover:bg-white/70 rounded-xl transition-colors"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  };

  const renderWeeklyView = () => {
    if (!weeklyData) return null;

    const categories = Object.entries(weeklyData.totals_by_category);
    const maxAmount = Math.max(...categories.map(([, amount]) => amount), 1);

    return (
      <div className="space-y-6">
        <div className="flex justify-between items-center">
          <h3 className="text-lg font-semibold text-gray-800">Weekly Overview</h3>
          <span className={`text-3xl font-bold ${getTotalColor(weeklyData.total)}`}>
            ₹{weeklyData.total.toFixed(2)}
          </span>
        </div>

        <div className="space-y-4">
          {categories.map(([category, amount]) => (
            <div key={category} className="glass-card rounded-2xl p-4 hover-lift">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-3">
                  <div className={`p-2 rounded-xl bg-gradient-to-r ${categoryColors[category] || 'from-gray-400 to-slate-500'}`}>
                    <span className="text-white text-sm">{categoryIcons[category] || '📦'}</span>
                  </div>
                  <span className="font-semibold text-gray-800">{category}</span>
                </div>
                <span className="text-lg font-bold text-red-600">₹{amount.toFixed(2)}</span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-2">
                <div
                  className={`h-2 rounded-full bg-gradient-to-r ${categoryColors[category] || 'from-gray-400 to-slate-500'}`}
                  style={{ width: `${(amount / maxAmount) * 100}%` }}
                />
              </div>
              <div className="text-right text-xs text-gray-500 mt-1">
                {((amount / weeklyData.total) * 100).toFixed(1)}% of total
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  };

  const renderMonthlyView = () => {
    if (!monthlyData) return null;

    const categories = Object.entries(monthlyData.totals_by_category).sort((a, b) => b[1] - a[1]);

    return (
      <div className="space-y-6">
        <div className="flex justify-between items-center">
          <h3 className="text-lg font-semibold text-gray-800">Monthly Analytics</h3>
          <span className={`text-3xl font-bold ${getTotalColor(monthlyData.total)}`}>
            ₹{monthlyData.total.toFixed(2)}
          </span>
        </div>

        <div className="grid gap-4">
          {categories.map(([category, amount]) => (
            <div key={category} className="glass-card rounded-2xl p-4 hover-lift">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                  <div className={`p-3 rounded-2xl bg-gradient-to-r ${categoryColors[category] || 'from-gray-400 to-slate-500'}`}>
                    <span className="text-white text-lg">{categoryIcons[category] || '📦'}</span>
                  </div>
                  <div>
                    <div className="font-semibold text-gray-800">{category}</div>
                    <div className="text-sm text-gray-600">
                      {((amount / monthlyData.total) * 100).toFixed(1)}% of monthly spend
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-xl font-bold text-red-600">₹{amount.toFixed(2)}</div>
                  <div className="text-xs text-gray-500">This month</div>
                </div>
              </div>
            </div>
          ))}
        </div>
        <MonthlyAnalyticsCharts categories={categoryBreakdown} dailyTotals={dailyTotals} />
      </div>
    );
  };

  const viewModeIcons = {
    daily: <Eye className="w-4 h-4" />,
    weekly: <BarChart3 className="w-4 h-4" />,
    monthly: <PieChart className="w-4 h-4" />,
    yearly: <BarChart3 className="w-4 h-4" />,
  };

  const renderComparison = () => {
    if (!comparison) return null;
    const isIncrease = comparison.difference > 0;
    const Indicator = isIncrease ? TrendingUp : TrendingDown;
    const percentage = comparison.percent_change === null
      ? 'n/a'
      : `${comparison.percent_change > 0 ? '+' : ''}${comparison.percent_change.toFixed(1)}%`;

    return (
      <section className="glass-card rounded-2xl p-5 mb-6">
        <div className="flex items-center justify-between gap-3 mb-4">
          <h3 className="font-semibold text-gray-800">This {comparison.period} vs previous {comparison.period}</h3>
          <span className={`flex items-center gap-1 font-semibold ${isIncrease ? 'text-red-600' : 'text-green-600'}`}>
            <Indicator className="w-4 h-4" />
            {percentage}
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <p className="text-xs text-gray-500">This period</p>
            <p className="text-lg font-bold text-gray-800">₹{comparison.current_period.total.toFixed(2)}</p>
            <p className="text-xs text-gray-500">{comparison.current_period.start} – {comparison.current_period.end}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500">Previous period</p>
            <p className="text-lg font-bold text-gray-800">₹{comparison.previous_period.total.toFixed(2)}</p>
            <p className="text-xs text-gray-500">{comparison.previous_period.start} – {comparison.previous_period.end}</p>
          </div>
          <div>
            <p className="text-xs text-gray-500">Difference</p>
            <p className={`text-lg font-bold ${isIncrease ? 'text-red-600' : 'text-green-600'}`}>
              {comparison.difference > 0 ? '+' : ''}₹{comparison.difference.toFixed(2)}
            </p>
            <p className="text-xs text-gray-500">Percent change: {percentage}</p>
          </div>
        </div>
      </section>
    );
  };

  return (
    <div className="glass-card rounded-3xl p-8 hover-lift">
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-3">
          <div className="p-3 bg-gradient-to-r from-green-500 to-emerald-600 rounded-2xl">
            <TrendingUp className="w-6 h-6 text-white" />
          </div>
          <div>
            <h2 className="text-2xl font-bold gradient-text">Expense Analytics</h2>
            <p className="text-gray-600 text-sm">Insights at a glance</p>
          </div>
        </div>
        <button
          onClick={refreshData}
          disabled={loading}
          className="p-3 bg-white/50 border border-gray-200 rounded-2xl hover:bg-white/80 transition-all duration-300 disabled:opacity-50"
        >
          <RefreshCw className={`w-5 h-5 text-gray-600 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* View Mode Selector */}
      <div className="flex flex-wrap gap-2 mb-6 p-2 bg-white/50 rounded-2xl">
        {(['daily', 'weekly', 'monthly', 'yearly'] as ViewMode[]).map(mode => (
          <button
            key={mode}
            onClick={() => setViewMode(mode)}
            className={`flex items-center gap-2 px-4 py-3 rounded-xl font-semibold capitalize transition-all duration-300 flex-1 ${viewMode === mode
              ? 'bg-gradient-to-r from-blue-500 to-purple-600 text-white shadow-lg'
              : 'text-gray-600 hover:text-gray-800 hover:bg-white/80'
              }`}
          >
            {viewModeIcons[mode]}
            {mode}
          </button>
        ))}
      </div>

      {/* Period selector */}
      {viewMode === 'yearly' ? (
        <div className="mb-8">
          <label className="flex items-center gap-2 text-sm font-semibold text-gray-700 mb-3">
            <Calendar className="w-4 h-4" />
            Select Year
          </label>
          <input
            type="number"
            min="2"
            max="9999"
            value={yearInput}
            onChange={(event) => setYearInput(event.target.value)}
            onBlur={() => {
              const nextYear = Number(yearInput);
              if (Number.isInteger(nextYear) && nextYear >= 2 && nextYear <= 9999) {
                setYear(nextYear);
              } else {
                setYearInput(String(year));
              }
            }}
            className="w-full px-4 py-3 bg-white/50 border border-gray-200 rounded-2xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>
      ) : (
      <div className="mb-8">
        <label className="flex items-center gap-2 text-sm font-semibold text-gray-700 mb-3">
          <Calendar className="w-4 h-4" />
          Select Date
        </label>
        <input
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className="w-full px-4 py-3 bg-white/50 border border-gray-200 rounded-2xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
        />
      </div>
      )}

      {/* Data Display */}
      <div className="min-h-[400px]">
        {loading ? (
          <div className="flex justify-center items-center py-20">
            <div className="flex flex-col items-center gap-3">
              <div className="w-12 h-12 border-4 border-blue-500/20 border-t-blue-500 rounded-full animate-spin" />
              <p className="text-gray-500">Loading analytics...</p>
            </div>
          </div>
        ) : analyticsError ? (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {analyticsError}
          </div>
        ) : (
          <>
            {renderComparison()}
            {viewMode === 'daily' && renderDailyView()}
            {viewMode === 'weekly' && renderWeeklyView()}
            {viewMode === 'monthly' && renderMonthlyView()}
            {viewMode === 'yearly' && <YearlyAnalyticsChart data={yearlyTotals} />}
          </>
        )}
      </div>
    </div>
  );
}