import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useRef, useState } from "react";
import {
  Image,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  ActivityIndicator,
} from "react-native";
import Animated, { useAnimatedStyle, useSharedValue, withRepeat, withTiming } from "react-native-reanimated";

import { sendChatMessage } from "../api/client";

const ORB_SIZE = 100;

export default function CheckInScreen({ navigation }) {
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState("");
  const [sending, setSending] = useState(false);
  const scrollViewRef = useRef(null);

  const scale = useSharedValue(1);
  useEffect(() => {
    scale.value = withRepeat(withTiming(1.08, { duration: 2000 }), -1, true);
  }, []);

  const orbStyle = useAnimatedStyle(() => ({
    transform: [{ scale: scale.value }],
  }));

  useEffect(() => {
    // Keep the transcript scrolled to the latest message as it grows.
    scrollViewRef.current?.scrollToEnd({ animated: true });
  }, [messages, sending]);

  const handleSend = async () => {
    const text = inputText.trim();
    if (!text || sending) return;

    // Prior turns only - not this message - and skip client-side error
    // bubbles, which aren't real assistant replies the backend should be
    // told it said.
    const history = messages
      .filter((message) => !message.isError)
      .map((message) => ({ role: message.role, content: message.content }));

    const userMessage = { id: `u-${Date.now()}`, role: "user", content: text };
    setMessages((prev) => [...prev, userMessage]);
    setInputText("");
    setSending(true);

    try {
      const result = await sendChatMessage(text, undefined, history);
      setMessages((prev) => [
        ...prev,
        { id: `a-${Date.now()}`, role: "assistant", content: result.response },
      ]);
    } catch (error) {
      console.error("Failed to send chat message:", error);
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          isError: true,
          content:
            "Couldn't reach Phizzy right now. Check that your phone and the backend server are on the same wifi network, then try again.",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      keyboardVerticalOffset={Platform.OS === "ios" ? 60 : 0}
    >
      <TouchableOpacity style={styles.closeBtn} onPress={() => navigation.goBack()}>
        <Ionicons name="close" size={36} color="black" />
      </TouchableOpacity>

      <Animated.View style={[styles.orbWrapper, orbStyle]}>
        <Image
          source={require("../../assets/phizzyy-icon.webp")}
          style={styles.orb}
          resizeMode="contain"
        />
      </Animated.View>

      <ScrollView
        ref={scrollViewRef}
        style={styles.messageList}
        contentContainerStyle={styles.messageListContent}
      >
        {messages.length === 0 && (
          <Text style={styles.emptyText}>Ask Phizzy anything about your recovery.</Text>
        )}

        {messages.map((message) => (
          <View
            key={message.id}
            style={[
              styles.bubble,
              message.role === "user" ? styles.userBubble : styles.assistantBubble,
              message.isError && styles.errorBubble,
            ]}
          >
            <Text
              style={[
                styles.bubbleText,
                message.role === "user" && styles.userBubbleText,
                message.isError && styles.errorBubbleText,
              ]}
            >
              {message.content}
            </Text>
          </View>
        ))}

        {sending && (
          <View style={[styles.bubble, styles.assistantBubble, styles.typingBubble]}>
            <ActivityIndicator size="small" color="#666" />
          </View>
        )}
      </ScrollView>

      <View style={styles.inputBar}>
        <TextInput
          style={styles.input}
          placeholder="Message Phizzy..."
          placeholderTextColor="#999"
          value={inputText}
          onChangeText={setInputText}
          onSubmitEditing={handleSend}
          returnKeyType="send"
          editable={!sending}
          multiline
        />
        <TouchableOpacity
          style={[styles.sendButton, (!inputText.trim() || sending) && styles.sendButtonDisabled]}
          onPress={handleSend}
          disabled={!inputText.trim() || sending}
          activeOpacity={0.8}
        >
          <Ionicons name="send" size={20} color="#FFFFFF" />
        </TouchableOpacity>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#CDEEFF",
  },
  closeBtn: {
    position: "absolute",
    top: 60,
    right: 25,
    zIndex: 10,
  },
  orbWrapper: {
    alignItems: "center",
    justifyContent: "center",
    marginTop: 70,
    marginBottom: 12,
  },
  orb: {
    width: ORB_SIZE,
    height: ORB_SIZE,
  },
  messageList: {
    flex: 1,
    paddingHorizontal: 20,
  },
  messageListContent: {
    paddingBottom: 16,
  },
  emptyText: {
    fontSize: 15,
    color: "#4A6B85",
    textAlign: "center",
    marginTop: 24,
  },
  bubble: {
    maxWidth: "80%",
    borderRadius: 18,
    paddingVertical: 10,
    paddingHorizontal: 14,
    marginBottom: 10,
  },
  userBubble: {
    alignSelf: "flex-end",
    backgroundColor: "#0B63F6",
  },
  assistantBubble: {
    alignSelf: "flex-start",
    backgroundColor: "#FFFFFF",
    shadowColor: "#000",
    shadowOpacity: 0.06,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },
  errorBubble: {
    backgroundColor: "#FEE2E2",
  },
  bubbleText: {
    fontSize: 15,
    lineHeight: 21,
    color: "#0A0A0A",
  },
  userBubbleText: {
    color: "#FFFFFF",
  },
  errorBubbleText: {
    color: "#B91C1C",
  },
  typingBubble: {
    paddingVertical: 12,
    paddingHorizontal: 18,
  },
  inputBar: {
    flexDirection: "row",
    alignItems: "flex-end",
    paddingHorizontal: 16,
    paddingTop: 10,
    paddingBottom: Platform.OS === "ios" ? 30 : 16,
    backgroundColor: "#CDEEFF",
    borderTopWidth: 1,
    borderTopColor: "rgba(0, 0, 0, 0.08)",
    gap: 10,
  },
  input: {
    flex: 1,
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    paddingHorizontal: 16,
    paddingVertical: 10,
    fontSize: 15,
    color: "#0A0A0A",
    maxHeight: 100,
  },
  sendButton: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: "#0B63F6",
    alignItems: "center",
    justifyContent: "center",
  },
  sendButtonDisabled: {
    backgroundColor: "#A9C6F5",
  },
});
