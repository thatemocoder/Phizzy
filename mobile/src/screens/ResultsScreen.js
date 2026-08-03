import React from 'react';
import {
  View,
  Text,
  ScrollView,
  TouchableOpacity,
  StyleSheet,
  SafeAreaView,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';

// route.params.analysis is the AnalyzeResponse returned by
// uploadWorkoutVideo() - see src/api/client.js.
export default function ResultsScreen({ navigation, route }) {
  const analysis = route.params?.analysis;

  if (!analysis) {
    // Shouldn't happen in the normal flow (WorkoutRecordingScreen always
    // passes it), but avoids a crash if this screen is ever reached
    // without params.
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.emptyText}>No workout results to show.</Text>
        <TouchableOpacity style={styles.doneButton} onPress={() => navigation.popToTop()}>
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
      </ScrollView>

      <TouchableOpacity style={styles.doneButton} onPress={() => navigation.popToTop()}>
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
