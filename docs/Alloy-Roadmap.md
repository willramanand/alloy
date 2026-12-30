# Alloy — Agni-First Multilingual IDE Roadmap

**Product Name:** **Alloy** (Agni-first, multilingual native GPU IDE built with Agni 0.18.0 + Seam/Veyl 0.11.0)
**Brand Mark:** Official 3-tongue Agni Flame (`assets/agni-flame.svg`) + Obsidian/Ember Design System (`#14161B` / `#1B1E24` / `#30343C` / `#FF914D` / `#66D9A3`, `JetBrains Mono` 14px + `Segoe UI Variable` 13px).

## 1. Language Support Tiers

| Language | Support Level | Priority | Implementation Scope |
|---|---|---|---|
| **Agni** | Native, comprehensive | **P0** | Native incremental parser, `agni lsp --stdio`, semantic tokens, live Type Layout & Ownership visualizer, `lldb-dap` debugger, 7 compiling project templates, refactoring |
| **Veyl UIX** | Native, comprehensive | **P0** | Native `@ui`/`@state`/`@event`/`<tag>`/`<style>` CSS tokenizer, outline, `.uix` <-> `.agni` parity diagnostics, live hot-reload inspection |
| **JSON, TOML, YAML** | Built-in | **P0** | Built-in syntax tokenizers, key/section outline, structural syntax validation (`agni.toml`, configs, manifests) |
| **Markdown** | Built-in with preview | **P0** | Built-in syntax tokenizer, heading outline, live GPU-rendered Markdown Preview (H1-H3, code fences, inline code, lists, blockquotes, rules) |
| **C** | Deep integration | **P1** | Native tokenizer, outline, `clangd` LSP bridge, mixed Agni+C `lldb-dap` debugging, FFI template & ABI struct layout inspection |
| **C++** | Deep integration | **P1** | Native tokenizer, outline, `clangd` LSP bridge, native debugging |
| **GLSL, HLSL, WGSL, Slang** | Deep integration | **P1** | Native shader tokenizers (types, intrinsics, semantics, stages `@vertex`/`@fragment`/`[shader(...)]`), shader outline, `slangd`/`glsl_analyzer` LSP detection |
| **SQL** | Integrated tooling | **P1** | Native SQL DDL/DML/type/function tokenizer, statement splitter, query outline, `sqls` LSP detection |
| **PowerShell, Bash** | Standard tooling | **P1** | Native shell/cmdlet/variable/pipe tokenizers, script outline, `powershell-editor-services`/`bash-language-server` LSP detection, integrated Win32 ConPTY execution |
| **Python** | Language server | **P2** | Syntax tokenizer + `pyright-langserver`/`pylsp` stdio LSP bridge |
| **JavaScript, TypeScript** | Language server | **P2** | Syntax tokenizers + `typescript-language-server` stdio LSP bridge |
| **HTML, CSS** | Language server | **P2** | Syntax tokenizers + `vscode-html-language-server`/`vscode-css-language-server` stdio LSP bridge |
| **Rust, Go, C#, Java** | Language server | **P3** | Syntax tokenizers + `rust-analyzer`, `gopls`, `csharp-ls`/`omnisharp`, `jdtls` stdio LSP bridge |

## 2. Investment Allocation

| Investment | Allocation |
|---|---:|
| Core editor, rendering and workspace | 40% |
| Native Agni and Veyl integration | 40% |
| Multilingual infrastructure | 15% |
| Third-party language integrations | 5% |
