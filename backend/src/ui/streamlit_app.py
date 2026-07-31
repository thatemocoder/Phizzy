"""
Phizzy - Optimized Live Tracking Dashboard
Ultra-fast live camera tracking with real analytics
"""

import streamlit as st
import cv2
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import sys
import os
from pathlib import Path
import time
from PIL import Image

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from vision.pose_detector import PoseDetector
from vision.biomechanics import BiomechanicsAnalyzer, ExerciseType
from behavioral.session_tracker import SessionTracker
from behavioral.pattern_detector import PatternDetector
from behavioral.nudge_engine import NudgeEngine

# Page config
st.set_page_config(
    page_title="Phizzy - Live Tracking",
    page_icon="🏃‍♂️",
    layout="wide"
)

# Custom CSS
st.markdown("""
<style>
    .stApp { font-size: 1.1rem; }
    .big-metric {
        font-size: 3rem;
        font-weight: bold;
        text-align: center;
        padding: 20px;
        border-radius: 10px;
        margin: 10px 0;
    }
    .metric-green { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); color: white; }
    .metric-blue { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; }
    .metric-orange { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; }
</style>
""", unsafe_allow_html=True)

# Initialize systems (cached)
@st.cache_resource
def init_systems():
    return {
        'tracker': SessionTracker(),
        'detector': PatternDetector(),
        'nudge': NudgeEngine()
    }

systems = init_systems()

# Session state
if 'user_id' not in st.session_state:
    st.session_state.user_id = "default_user"
if 'current_session_id' not in st.session_state:
    st.session_state.current_session_id = None
if 'session_active' not in st.session_state:
    st.session_state.session_active = False
if 'camera_active' not in st.session_state:
    st.session_state.camera_active = False

# Main
def main():
    st.title("🏃‍♂️ Phizzy - Live Rehabilitation Tracker")
    
    # Sidebar
    with st.sidebar:
        st.header("📍 Navigation")
        page = st.radio("", ["🎥 Live Tracking", "📊 Analytics", "🤖 AI Insights", "💬 Motivation"])
        
        st.markdown("---")
        st.header("👤 User")
        st.text(st.session_state.user_id)
        
        try:
            metrics = systems['tracker'].calculate_engagement_metrics(st.session_state.user_id)
            st.metric("Sessions", metrics.total_sessions)
            st.metric("Streak", f"{metrics.current_streak_days} days")
        except:
            st.info("No data yet")
    
    # Route
    if page == "🎥 Live Tracking":
        show_live_tracking()
    elif page == "📊 Analytics":
        show_analytics()
    elif page == "🤖 AI Insights":
        show_insights()
    elif page == "💬 Motivation":
        show_motivation()


def show_live_tracking():
    """Live camera tracking - OPTIMIZED"""
    st.header("🎥 Live Exercise Tracking")
    
    # Controls
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        exercise_type = st.selectbox(
            "Exercise",
            ["Squat", "Knee Extension", "Shoulder Abduction", "Leg Raise"]
        )
    
    with col2:
        target_reps = st.number_input("Target", 5, 50, 10)
    
    with col3:
        if not st.session_state.camera_active:
            if st.button("▶️ Start Camera", use_container_width=True):
                st.session_state.camera_active = True
                st.rerun()
        else:
            if st.button("⏸️ Stop Camera", use_container_width=True):
                st.session_state.camera_active = False
                st.rerun()
    
    with col4:
        if not st.session_state.session_active and st.session_state.camera_active:
            if st.button("📊 Start Session", use_container_width=True):
                # Start tracking session
                session_id = systems['tracker'].start_session(
                    user_id=st.session_state.user_id,
                    exercise_type=exercise_type.lower().replace(" ", "_"),
                    target_reps=target_reps
                )
                st.session_state.current_session_id = session_id
                st.session_state.session_active = True
                st.session_state.session_start_time = time.time()
                st.session_state.rep_count = 0
                st.session_state.form_scores = []
                st.success(f"Session {session_id} started!")
                st.rerun()
        elif st.session_state.session_active:
            if st.button("✅ End Session", use_container_width=True):
                end_current_session()
                st.rerun()
    
    st.markdown("---")
    
    # Camera feed
    if st.session_state.camera_active:
        col_video, col_metrics = st.columns([2, 1])
        
        with col_video:
            st.subheader("📹 Camera View")
            
            # Initialize detector
            detector = PoseDetector(model_complexity=0)  # Use fastest model
            analyzer = BiomechanicsAnalyzer()
            
            # Camera
            cap = cv2.VideoCapture(0)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cap.set(cv2.CAP_PROP_FPS, 30)
            
            if not cap.isOpened():
                st.error("❌ Cannot open camera. Check permissions.")
                st.session_state.camera_active = False
                st.rerun()
            
            # Frame placeholder
            frame_placeholder = st.empty()
            
            # Rep counting state
            if 'is_down' not in st.session_state:
                st.session_state.is_down = False
            if 'rep_count' not in st.session_state:
                st.session_state.rep_count = 0
            if 'form_scores' not in st.session_state:
                st.session_state.form_scores = []
            
            # FPS tracking
            fps_display = st.empty()
            frame_count = 0
            start_time = time.time()
            
            # Process frames
            stop_button = st.button("⏹️ Stop")
            
            while st.session_state.camera_active and not stop_button:
                ret, frame = cap.read()
                if not ret:
                    st.error("Failed to read frame")
                    break
                
                frame_count += 1
                
                # Process every frame (no skipping for now)
                landmarks = detector.detect(frame)
                
                current_form_score = 0
                
                if landmarks:
                    # Analyze
                    exercise_map = {
                        "Squat": ExerciseType.SQUAT,
                        "Knee Extension": ExerciseType.KNEE_EXTENSION,
                        "Shoulder Abduction": ExerciseType.SHOULDER_ABDUCTION,
                        "Leg Raise": ExerciseType.LEG_RAISE
                    }
                    metrics = analyzer.analyze_frame(landmarks, exercise_map[exercise_type])
                    
                    current_form_score = metrics.form_quality_score
                    
                    if st.session_state.session_active:
                        st.session_state.form_scores.append(current_form_score)
                    
                    # Count reps (simple knee angle detection)
                    if 'left_knee' in metrics.joint_angles:
                        angle = metrics.joint_angles['left_knee']
                        
                        if angle < 120 and not st.session_state.is_down:
                            st.session_state.is_down = True
                        elif angle > 150 and st.session_state.is_down:
                            st.session_state.is_down = False
                            st.session_state.rep_count += 1
                    
                    # Draw landmarks
                    frame = detector.draw_landmarks(frame, landmarks)
                    
                    # Overlay info
                    cv2.putText(frame, f"Form: {current_form_score:.0f}/100",
                               (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    cv2.putText(frame, f"Reps: {st.session_state.rep_count}/{target_reps}",
                               (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    
                    if metrics.compensation_detected:
                        cv2.putText(frame, "WARNING: Check form!",
                                   (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                
                # Calculate FPS
                if frame_count % 30 == 0:
                    elapsed = time.time() - start_time
                    fps = frame_count / elapsed
                    fps_display.info(f"FPS: {fps:.1f}")
                
                # Display frame
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frame_placeholder.image(frame_rgb, channels="RGB", use_column_width=True)
                
                # Small delay to prevent blocking
                time.sleep(0.001)
            
            # Cleanup
            cap.release()
            detector.close()
        
        with col_metrics:
            st.subheader("📊 Live Metrics")
            
            # Current rep count
            st.markdown(f"""
            <div class="big-metric metric-green">
                {st.session_state.rep_count}
            </div>
            <p style='text-align: center; font-size: 1.2rem;'>Reps Completed</p>
            """, unsafe_allow_html=True)
            
            # Form score
            if st.session_state.form_scores:
                avg_form = np.mean(st.session_state.form_scores[-10:])  # Last 10 frames
                st.markdown(f"""
                <div class="big-metric metric-blue">
                    {avg_form:.0f}
                </div>
                <p style='text-align: center; font-size: 1.2rem;'>Form Score</p>
                """, unsafe_allow_html=True)
            
            # Progress
            if target_reps > 0:
                progress = min(st.session_state.rep_count / target_reps, 1.0)
                st.progress(progress)
                st.markdown(f"<p style='text-align: center;'>{progress*100:.0f}% Complete</p>", unsafe_allow_html=True)
            
            # Session time
            if st.session_state.session_active:
                elapsed = time.time() - st.session_state.session_start_time
                st.markdown(f"""
                <div class="big-metric metric-orange">
                    {elapsed/60:.1f}
                </div>
                <p style='text-align: center; font-size: 1.2rem;'>Minutes</p>
                """, unsafe_allow_html=True)
    
    else:
        st.info("👆 Click 'Start Camera' to begin live tracking")
        
        st.markdown("### 📝 Quick Tips")
        st.markdown("""
        - Position yourself 6-8 feet from camera
        - Ensure full body is visible
        - Good lighting helps accuracy
        - Start camera first, then start session
        """)


def end_current_session():
    """End the current tracking session"""
    if st.session_state.current_session_id and st.session_state.session_active:
        duration = time.time() - st.session_state.session_start_time
        
        systems['tracker'].end_session(
            session_id=st.session_state.current_session_id,
            reps_completed=st.session_state.rep_count,
            form_scores=st.session_state.form_scores,
            compensation_detected=False,
            pain_reported=False
        )
        
        # Generate nudge
        if st.session_state.form_scores:
            avg_form = np.mean(st.session_state.form_scores)
            nudge = systems['nudge'].generate_post_session_nudge(
                user_id=st.session_state.user_id,
                session_id=st.session_state.current_session_id,
                reps_completed=st.session_state.rep_count,
                form_score=avg_form,
                target_reps=10
            )
            st.success(f"✅ Session complete! {st.session_state.rep_count} reps")
            st.info(f"💬 {nudge}")
        
        # Reset
        st.session_state.session_active = False
        st.session_state.current_session_id = None


def show_analytics():
    """Analytics page"""
    st.header("📊 Progress Analytics")
    
    try:
        sessions = systems['tracker'].get_user_sessions(st.session_state.user_id, limit=30)
        
        if not sessions:
            st.warning("No session data yet. Complete exercises to see analytics!")
            return
        
        metrics = systems['tracker'].calculate_engagement_metrics(st.session_state.user_id)
        
        # Overview
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Sessions", metrics.total_sessions)
        col2.metric("Total Reps", metrics.total_reps)
        col3.metric("Avg Form", f"{metrics.avg_form_score:.0f}/100")
        col4.metric("Streak", f"{metrics.current_streak_days} days")
        
        st.markdown("---")
        
        # Charts
        df = pd.DataFrame([{
            'Date': s.start_time.strftime('%Y-%m-%d') if s.start_time else 'Unknown',
            'Form Score': s.avg_form_score,
            'Reps': s.reps_completed
        } for s in reversed(sessions)])
        
        col1, col2 = st.columns(2)
        
        with col1:
            fig = px.line(df, x='Date', y='Form Score', title='Form Score Trend', markers=True)
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            fig = px.bar(df, x='Date', y='Reps', title='Reps Per Session')
            st.plotly_chart(fig, use_container_width=True)
        
    except Exception as e:
        st.error(f"Error: {e}")


def show_insights():
    """AI insights"""
    st.header("🤖 AI Insights")
    
    try:
        risk = systems['detector'].predict_disengagement_risk(st.session_state.user_id)
        
        col1, col2 = st.columns([1, 2])
        
        with col1:
            risk_colors = {'low': 'green', 'medium': 'orange', 'high': 'red', 'critical': 'darkred'}
            st.markdown(f"""
            <div style='text-align: center; padding: 40px; background-color: {risk_colors[risk.risk_level]}; 
                        color: white; border-radius: 15px;'>
                <h1>{risk.risk_score:.0f}</h1>
                <h3>{risk.risk_level.upper()}</h3>
            </div>
            """, unsafe_allow_html=True)
        
        with col2:
            st.markdown("**Contributing Factors:**")
            for factor in risk.contributing_factors:
                st.markdown(f"• {factor}")
        
        st.markdown("---")
        st.markdown("**Recommended Actions:**")
        for action in risk.recommended_actions[:3]:
            st.markdown(f"→ {action}")
        
    except Exception as e:
        st.error(f"Error: {e}")


def show_motivation():
    """Motivation page"""
    st.header("💬 Motivation")
    
    try:
        nudge = systems['nudge'].generate_adaptive_nudge(st.session_state.user_id)
        
        st.success(nudge['message'])
        
        st.markdown("---")
        st.subheader("📚 Learn More")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("💡 Pain vs Discomfort"):
                edu = systems['nudge'].generate_educational_nudge("pain_vs_discomfort")
                st.info(edu)
        
        with col2:
            if st.button("🎯 Form Tips"):
                edu = systems['nudge'].generate_educational_nudge("form_over_reps")
                st.info(edu)
        
    except Exception as e:
        st.error(f"Error: {e}")


if __name__ == "__main__":
    main()