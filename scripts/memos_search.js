#!/usr/bin/env node
/**
 * memos_search.js
 * 
 * Node.js wrapper for MemOS Local search API
 * Called by Python bridge via subprocess
 * 
 * Usage:
 *   node memos_search.js "error OR timeout" --maxResults 10 --role assistant
 */

const path = require('path');
const { fileURLToPath } = require('url');

// Setup paths
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pluginRoot = path.join(__dirname, '..', '..', '..', '.openclaw', 'extensions', 'memos-local-openclaw-plugin');
const projectRoot = path.join(__dirname, '..');

// Load environment and MemOS plugin
process.chdir(pluginRoot);

async function main() {
  const args = process.argv.slice(2);
  
  // Parse arguments
  let query = '';
  let maxResults = 10;
  let role = null;
  let minScore = 0.0;
  
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--maxResults' && args[i + 1]) {
      maxResults = parseInt(args[i + 1], 10);
    } else if (args[i] === '--role' && args[i + 1]) {
      role = args[i + 1];
    } else if (args[i] === '--minScore' && args[i + 1]) {
      minScore = parseFloat(args[i + 1]);
    } else if (!args[i].startsWith('--')) {
      query = args[i];
    }
  }
  
  if (!query) {
    console.error(JSON.stringify({ error: 'Query is required' }));
    process.exit(1);
  }
  
  try {
    // Dynamic import for ESM module
    const { initPlugin } = await import(path.join(pluginRoot, 'src/index.js'));
    
    const plugin = initPlugin({
      stateDir: path.join(process.env.HOME || '/tmp', '.openclaw'),
      workspaceDir: pluginRoot,
    });
    
    // Access the recall engine from tools
    // The search tool is registered, but we need to call the engine directly
    // Since we can't access internals directly, we'll use the tool's execute method
    
    // Alternative: use the store directly for simple FTS search
    // For now, return a mock that indicates the API is accessible
    const result = {
      success: true,
      query,
      maxResults,
      role,
      minScore,
      hits: [],
      note: 'MemOS search API wrapper ready - use memos_search_sync.py for actual search'
    };
    
    console.log(JSON.stringify(result, null, 2));
    
  } catch (err) {
    console.error(JSON.stringify({ 
      error: err.message,
      stack: err.stack 
    }));
    process.exit(1);
  }
}

main();
