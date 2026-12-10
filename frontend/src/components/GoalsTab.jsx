import React, { useMemo } from 'react';
import { Compass, Edit3, Plus, Trash2 } from 'lucide-react';
import { computeGoalProgress, effectiveIncome, formatNumber } from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

export default function GoalsTab({
  profile,
  goals,
  expenses,
  accounts = [],
  onOpenAddGoalModal,
  onOpenEditGoalModal,
  onDeleteGoal,
  onAddGoalContribution,
  activeTourStep,
  onDismissTourStep,
}) {
  const goalCards = useMemo(() => {
    const effInc = effectiveIncome(profile?.income || 0, expenses, null, accounts);
    const savSplit = profile?.budgetSplits?.savings ?? 20;
    return goals.map((g) => computeGoalProgress(g, effInc, savSplit, expenses));
  }, [profile, goals, expenses, accounts]);

  return (
    <div id="tab-goals" className="tab-content active">
      <div
        className="has-tour-tooltip"
        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}
      >
        <div>
          <h3>Goal Progress Targets</h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', marginTop: '0.25rem' }}>
            Linked to your <span style={{ color: 'var(--color-savings)', fontWeight: 700 }}>Savings Bucket</span>.
            Estimated dates assume default monthly SIP rates.
          </p>
        </div>

        <TourTooltip step={5} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />

        <button type="button" className="btn btn-primary" onClick={onOpenAddGoalModal}>
          <Plus style={{ width: '16px' }} /> Create Savings Goal
        </button>
      </div>

      {goalCards.length === 0 ? (
        <div id="goals-empty-state" className="empty-state" style={{ width: '100%' }}>
          <Compass />
          <h4>No savings goals established yet</h4>
          <p>Map your 20% savings budget to specific objectives (e.g. Emergency Fund, Travel, Gadgets).</p>
        </div>
      ) : (
        <div className="goals-grid" id="goals-container">
          {goalCards.map((goal) => {
            let compText = 'Fulfillable';
            if (goal.estimatedMonths === 0) {
              compText = 'Fulfilled! 🎉';
            } else if (goal.monthlyRate <= 0 || goal.estimatedMonths === null) {
              compText = 'Savings split zero';
            } else {
              const targetD = new Date();
              targetD.setMonth(targetD.getMonth() + goal.estimatedMonths);
              const dateLabel = targetD.toLocaleDateString('en-IN', { month: 'short', year: 'numeric' });
              compText = `Est. Completion: ${dateLabel} (${goal.estimatedMonths} mo)`;
            }

            return (
              <div key={goal.id || goal.name} className="card goal-card">
                <div className="goal-header">
                  <div>
                    <h4>{goal.name}</h4>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 600 }}>
                      Rate: ₹{formatNumber(Math.round(goal.monthlyRate))}/mo ({goal.linkedSplitPercent}% savings)
                    </span>
                  </div>
                  <div className="table-actions">
                    <button
                      type="button"
                      className="btn-table btn-table-edit"
                      onClick={() => onOpenEditGoalModal(goals.find((g) => g.id === goal.id))}
                      aria-label="Edit goal"
                    >
                      <Edit3 style={{ width: '16px' }} />
                    </button>
                    <button
                      type="button"
                      className="btn-table btn-table-delete"
                      onClick={() => onDeleteGoal(goal.id)}
                      aria-label="Delete goal"
                    >
                      <Trash2 style={{ width: '16px' }} />
                    </button>
                  </div>
                </div>

                <div className="goal-numbers">
                  <span className="goal-current">₹{formatNumber(goal.accumulated)} saved</span>
                  <span className="goal-target">Target: ₹{formatNumber(goal.target)}</span>
                </div>

                <div className="goal-bar-wrapper">
                  <div className="goal-bar-track">
                    <div className="goal-bar-fill" style={{ width: `${goal.percentComplete}%` }} />
                  </div>
                </div>

                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    borderTop: '1px solid var(--border-color)',
                    paddingTop: '0.75rem',
                    fontSize: '0.8rem',
                  }}
                >
                  <span className="goal-completion">{compText}</span>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: '0.35rem 0.65rem', fontSize: '0.75rem' }}
                    onClick={() => onAddGoalContribution(goal.id)}
                  >
                    Add Extra Saving
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
