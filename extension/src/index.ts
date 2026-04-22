/**
 * memos-v-evolver Extension
 * 
 * OpenClaw Extension for bridging MemOS Local and EvoMap Evolver
 * 
 * Provides:
 * - Skill: memos-v-evolve (trigger evolver manually)
 * - Bridge: File-based communication between MemOS and Evolver
 * - CLI: memos2evolver command for scripting
 */

import type { OpenClawExtension } from 'openclaw';

export const extension: OpenClawExtension = {
  id: 'memos-v-evolver',
  name: 'MemOS ↔ Evolver Bridge',
  version: '1.0.0',
  
  async onLoad(context) {
    console.log('[memos-v-evolver] Extension loaded');
    
    // Register bridge commands
    // The actual bridge is implemented in Python (py/)
    // This TS extension provides the skill and coordination
    
    return {
      skills: ['memos-v-evolve'],
    };
  },
  
  async onUnload() {
    console.log('[memos-v-evolver] Extension unloaded');
  },
};

export default extension;
