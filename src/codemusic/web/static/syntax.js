// Render each line separately so both the editor and the note timeline can
// address source lines. Tokenize the whole document for multiline constructs.

// The bundled Prism has no ABAP grammar: a compact one for comments, strings and keywords.
if (window.Prism && !Prism.languages.abap) {
  Prism.languages.abap = {
    "comment-line": {pattern: /^\*.*/m, alias: "comment", greedy: true},
    string: {pattern: /'(?:''|[^'\r\n])*'|`(?:``|[^`\r\n])*`|\|(?:\\.|[^\\|\r\n])*\|/, greedy: true},
    comment: {pattern: /".*/, greedy: true},
    keyword: /\b(?:REPORT|PROGRAM|DATA|TYPES?|BEGIN|END|OF|CONSTANTS|FIELD-SYMBOLS|CLASS|DEFINITION|IMPLEMENTATION|PUBLIC|PRIVATE|PROTECTED|SECTION|METHODS?|ENDMETHOD|ENDCLASS|FORM|ENDFORM|PERFORM|FUNCTION|ENDFUNCTION|CALL|IF|ELSEIF|ELSE|ENDIF|CASE|WHEN|OTHERS|ENDCASE|LOOP|AT|ENDLOOP|DO|TIMES|ENDDO|WHILE|ENDWHILE|TRY|CATCH|CLEANUP|ENDTRY|RAISE|EXCEPTION|SELECT|SINGLE|FROM|WHERE|INTO|TABLE|ENDSELECT|UP|TO|ROWS|ORDER|GROUP|BY|APPEND|INSERT|MODIFY|DELETE|READ|WITH|KEY|SORT|ASCENDING|DESCENDING|WRITE|RETURN|EXIT|CONTINUE|CHECK|NEW|VALUE|REF|IMPORTING|EXPORTING|CHANGING|RETURNING|RAISING|STANDARD|SORTED|HASHED|EMPTY|LENGTH|DECIMALS|IS|INITIAL|NOT|AND|OR|EQ|NE|LT|GT|LE|GE|IN|ME|PARAMETERS|CLEAR|FREE|MOVE|CONCATENATE|SPLIT|CONDENSE|LINES)\b/i,
    number: /\b\d+\b/,
    operator: /->|=>|[-+*/=<>]|\b(?:MOD|DIV)\b/i,
    punctuation: /[.,:()[\]{}@~#]/,
  };
}

const sourceSyntax = (() => {
  const grammars = {asm: "nasm", html: "markup", dockerfile: "docker"};
  const signatures = [
    ["php", /<\?php\b/],
    ["abap", /^\s*REPORT\s+\w+\s*\.|\bEND(?:LOOP|METHOD|CLASS|FORM|IF|DO|CASE|TRY|SELECT)\s*\.|\bLOOP\s+AT\s+\w+|\bDATA\s*\(\s*\w+\s*\)/im],
    ["bash", /^#!.*\b(?:bash|sh|zsh)\b|^\s*(?:echo|fi|esac)\b/m],
    ["dockerfile", /^(?:\s*(?:#|ARG\b)[^\n]*\n)*\s*FROM\s+\S+/],
    ["html", /^\s*<(?:!doctype|html|div|section|svg)\b/i],
    ["tsx", /(?:\breturn|=>)\s*\(?\s*<[a-zA-Z][\w.]*(?=[\s/>])/],
    ["typescript", /\b(?:interface|type)\s+\w+\s*[={]|\b(?:const|let)\s+\w+\s*:/],
    ["zig", /@import\("|pub fn \w+\([^)]*\)\s*!?void/],
    ["elixir", /\bdefmodule\b|^\s*def\s+\w+.*\bdo\s*$/m],
    ["rust", /\b(?:fn\s+\w+|let mut|impl\s+\w+|println!)/],
    ["swift", /\bfunc\s+\w+\([^)]*\)\s*->|\bimport (?:SwiftUI|Foundation)/],
    ["go", /^package\s+\w+|^\s*func\s+\w+\(/m],
    ["kotlin", /\bfun\s+\w+\s*\(/],
    ["csharp", /\b(?:using System|namespace\s+[\w.]+\s*[;{]|Console\.Write)/],
    ["cpp", /\bstd::|#include\s*<iostream>/],
    ["c", /^\s*#\s*include\b|\bint main\s*\(/m],
    ["java", /\b(?:public class|public static void|import java\.)/],
    ["dart", /\b(?:import ['"]dart:|void main\(\)\s*(?:async\s*)?\{)/],
    ["scala", /\b(?:object\s+\w+\s+extends|def\s+\w+\([^)]*\)\s*:[ \t]*\w+[ \t]*=)/],
    ["ruby", /^\s*(?:puts\b|require_relative\b|def\s+[\w!?]+(?:\([^)]*\))?\s*$)/m],
    ["asm", /^\s*(?:section\s+\.|global\s+_start|mov\s+\w+,)/im],
    ["powershell", /\b(?:param\s*\(\s*\$|(?:Get|Write|Set|Where|Sort|ForEach)-\w+)/i],
    ["sql", /\bselect\b[\s\S]*\bfrom\b|^\s*select\s+\S[^;\r\n]*;\s*$|\b(?:create table|insert into)\b/i],
    ["hcl", /^\s*(?:(?:resource|provider|variable|module)\s+"|(?:locals|terraform)\s*\{)/m],
    ["solidity", /\bpragma solidity\b|\bcontract\s+\w+\s*\{/],
    ["clojure", /\((?:defn?|ns|let)\s/],
    ["haskell", /^\w+\s*::|^module\s+\S+\s+where/m],
    ["julia", /\busing\s+(?:Plots|LinearAlgebra)|\bfunction\s+\w+!\(|^\s*function\s+\w+\([^\n]*\)\s*\n[\s\S]*?(?:\b\w+!\(|\b[A-Z]\w*\[\]|::\w)/m],
    ["lua", /\blocal\s+(?:function\s+)?\w+|^\s*function\s+\w+\([^\n]*\)\s*$[\s\S]*?^\s*end\b/m],
    ["fortran", /^\s*(?:program\s+\w+|implicit none|end subroutine)\b/im],
    ["cobol", /\bIDENTIFICATION DIVISION\./i],
    ["perl", /\buse (?:strict|warnings);|\bmy\s+[$@%]\w+/],
    ["r", /\b\w+\s*<-\s*/],
    ["python", /(?:^\s*(?:async\s+)?(?:def|class)\s+\w+.*:|^\s*from\s+\S+\s+import\s|^\s*(?:import\s+\w+\s*$|print\()|\b(?:elif|None|True|False)\b)/m],
    ["javascript", /\b(?:const|let|var|function|console\.log|export default)\b|=>/],
    ["toml", /^\s*\[[\w.-]+\]\s*$[\s\S]*?^\s*[\w.-]+\s*=\s*["'\[]/m],
    ["ini", /^\s*\[[\w.-]+\]\s*$/m],
    ["scss", /^\s*\$[\w-]+\s*:/m],
    ["css", /(?:^|[\s.#])[\w-]+\s*\{\s*[\w-]+\s*:\s*[^;{}\r\n]+[;}]/],
    ["yaml", /^\s*[\w-]+:\s+/m],
    ["markdown", /^#{1,6}\s+\S/m],
  ];

  function language(source, select, filename) {
    if (select.value !== "auto") return select.value;
    if (/^(?:Dockerfile(?:\.|$)|Containerfile$)/i.test(filename)) return "dockerfile";
    const extension = filename.split(".").pop().toLowerCase();
    if (extension && filename.includes(".")) {
      if (extension === "jsx") return "jsx";
      for (const option of select.options) {
        if (option.dataset.extensions?.split(" ").includes(extension)) return option.value;
      }
    }
    const sample = source.slice(0, 8192);
    if (source.length <= 100000 && /^\s*[{[]/.test(source)) {
      try {
        JSON.parse(source);
        return "json";
      } catch {
        // Continue with language signatures for code starting with a bracket.
      }
    }
    return signatures.find(([, pattern]) => pattern.test(sample))?.[0] || "text";
  }

  function lines(source, language) {
    const rows = [document.createElement("span")];
    function append(token, classes) {
      if (Array.isArray(token)) {
        for (const part of token) append(part, classes);
      } else if (typeof token === "string") {
        token.split("\n").forEach((part, index) => {
          if (index) rows.push(document.createElement("span"));
          if (!part) return;
          const row = rows[rows.length - 1];
          if (!classes) {
            row.append(part);
            return;
          }
          const span = document.createElement("span");
          span.className = "token " + classes;
          span.textContent = part;
          row.append(span);
        });
      } else {
        append(token.content, [token.type].concat(token.alias || []).join(" "));
      }
    }
    const grammar = window.Prism?.languages[grammars[language] || language];
    append(grammar ? Prism.tokenize(source, grammar) : source, "");
    return rows;
  }
  return {language, lines};
})();
