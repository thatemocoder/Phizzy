import React, { useState } from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
  ActivityIndicator,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';

import { getNudge } from '../api/client';

// route.params.analysis is the AnalyzeResponse returned by
// uploadWorkoutVideo() - see src/api/client.js.
export default function ResultsScreen({ navigation, route }) {
  const analysis = route.params?.analysis;

  const [nudgeMessage, setNudgeMessage] = useState(null);
  const [nudgeLoading, setNudgeLoading] = useState(false);
  const [nudgeError, setNudgeError] = useState(null);

  // popToTop() no-ops when Results is the only screen on the stack - which
  // happens when WorkoutRecording was reached via the phizzyy://workout deep
  // link (it becomes the root, then navigation.replace('Results', ...) swaps
  // it in-place rather than pushing on top of anything). canGoBack() is
  // false in exactly that case, so fall back to an explicit reset to Home
  // instead of relying on a pop that has nothing to pop to.
  const handleDone = () => {
    if (navigation.canGoBack()) {
      navigation.popToTop();
    } else {
      navigation.reset({ index: 0, routes: [{ name: 'MainTabs' }] });
    }
  };

  const handleGetNudge = async () => {
    setNudgeLoading(true);
    setNudgeError(null);
    setNudgeMessage(null);
    try {
      // "default_user" until the app has real user accounts/auth - matches
      // the backend's own default for this param.
      const nudge = await getNudge('default_user');
      setNudgeMessage(nudge.message);
    } catch (error) {
      console.error('Failed to fetch nudge:', error);
      setNudgeError("Couldn't reach Phizzy for a tip right now. Try again in a moment.");
    } finally {
      setNudgeLoading(false);
    }
  };

  if (!analysis) {
    // Shouldn't happen in the normal flow (WorkoutRecordingScreen always
    // passes it), but avoids a crash if this screen is ever reached
    // without params.
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.emptyText}>No workout results to show.</Text>
        <TouchableOpacity style={styles.doneButton} onPress={handleDone}>
          <Text style={styles.doneButtonText}>Back Home</Text>
        </TouchableOpacity>
      </SafeAreaView>
    );
  }

  const {
    rep_count,
    avg_form_score,
    min_form_score,
    max_form_score,
    compensation_detected,
    reps,
  } = analysis;

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.scrollContent}>
        <View style={styles.headerRow}>
          <Ionicons name="checkmark-circle" size={48} color="#22C55E" />
          <Text style={styles.title}>Workout Complete</Text>
        </View>

        <View style={styles.summaryCard}>
          <View style={styles.summaryItem}>
            <Text style={styles.summaryValue}>{rep_count}</Text>
            <Text style={styles.summaryLabel}>Reps</Text>
          </View>
          <View style={styles.summaryItem}>
            <Text style={styles.summaryValue}>{avg_form_score.toFixed(0)}</Text>
            <Text style={styles.summaryLabel}>Avg Form Score</Text>
          </View>
        </View>

        <Text style={styles.rangeText}>
          Form score ranged {min_form_score.toFixed(0)}-{max_form_score.toFixed(0)}
        </Text>

        {compensation_detected && (
          <View style={styles.warningBanner}>
            <Ionicons name="warning" size={20} color="#B45309" />
            <Text style={styles.warningText}>
              Compensation detected in at least one rep - watch your form.
            </Text>
          </View>
        )}

        <Text style={styles.sectionTitle}>Per-Rep Breakdown</Text>
        {reps.map((rep) => (
          <View key={rep.rep_number} style={styles.repRow}>
            <Text style={styles.repNumber}>Rep {rep.rep_number}</Text>
            <Text style={styles.repDetail}>
              Form {rep.avg_form_score.toFixed(0)} · {rep.duration_seconds.toFixed(1)}s
              {rep.compensation_detected ? ' · compensation' : ''}
            </Text>
          </View>
        ))}

        {nudgeMessage && (
          <View style={styles.nudgeCard}>
            <Ionicons name="chatbubble-ellipses" size={22} color="#0B63F6" />
            <Text style={styles.nudgeText}>{nudgeMessage}</Text>
          </View>
        )}

        {nudgeError && <Text style={styles.nudgeErrorText}>{nudgeError}</Text>}

        <TouchableOpacity
          style={styles.nudgeButton}
          onPress={handleGetNudge}
          activeOpacity={0.8}
          disabled={nudgeLoading}
        >
          {nudgeLoading ? (
            <ActivityIndicator size="small" color="#0B63F6" />
          ) : (
            <>
              <Ionicons name="sparkles" size={18} color="#0B63F6" />
              <Text style={styles.nudgeButtonText}>Get a tip from Phizzy</Text>
            </>
          )}
        </TouchableOpacity>
      </ScrollView>

      <TouchableOpacity style={styles.doneButton} onPress={handleDone}>
        <Text style={styles.doneButtonText}>Done</Text>
      </TouchableOpacity>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#FFFFFF',
  },
  scrollContent: {
    padding: 24,
    paddingBottom: 16,
  },
  emptyText: {
    fontSize: 16,
    color: '#666',
    textAlign: 'center',
    marginTop: 40,
  },
  headerRow: {
    alignItems: 'center',
    marginBottom: 24,
  },
  title: {
    fontSize: 24,
    fontWeight: '800',
    color: '#0A0A0A',
    marginTop: 12,
  },
  summaryCard: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    backgroundColor: '#F5F5F5',
    borderRadius: 16,
    paddingVertical: 20,
    marginBottom: 12,
  },
  summaryItem: {
    alignItems: 'center',
  },
  summaryValue: {
    fontSize: 32,
    fontWeight: '800',
    color: '#0B63F6',
  },
  summaryLabel: {
    fontSize: 14,
    color: '#666',
    marginTop: 4,
  },
  rangeText: {
    fontSize: 14,
    color: '#666',
    textAlign: 'center',
    marginBottom: 16,
  },
  warningBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FEF3C7',
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
    gap: 8,
  },
  warningText: {
    flex: 1,
    fontSize: 14,
    color: '#92400E',
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: '#0A0A0A',
    marginBottom: 8,
  },
  repRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: '#EEEEEE',
  },
  repNumber: {
    fontSize: 16,
    fontWeight: '600',
    color: '#0A0A0A',
  },
  repDetail: {
    fontSize: 14,
    color: '#666',
  },
  nudgeCard: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    backgroundColor: '#EFF6FF',
    borderRadius: 12,
    padding: 14,
    marginTop: 20,
    gap: 10,
  },
  nudgeText: {
    flex: 1,
    fontSize: 14,
    color: '#1E3A8A',
    lineHeight: 20,
  },
  nudgeErrorText: {
    fontSize: 13,
    color: '#B91C1C',
    marginTop: 20,
    textAlign: 'center',
  },
  nudgeButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#FFFFFF',
    borderWidth: 2,
    borderColor: '#0B63F6',
    borderRadius: 16,
    paddingVertical: 14,
    marginTop: 12,
    gap: 8,
    minHeight: 48,
  },
  nudgeButtonText: {
    color: '#0B63F6',
    fontSize: 16,
    fontWeight: '700',
  },
  doneButton: {
    backgroundColor: '#0B63F6',
    borderRadius: 16,
    paddingVertical: 16,
    marginHorizontal: 24,
    marginBottom: 24,
    alignItems: 'center',
  },
  doneButtonText: {
    color: '#FFFFFF',
    fontSize: 18,
    fontWeight: '700',
  },
});
