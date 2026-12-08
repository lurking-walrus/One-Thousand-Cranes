// Parses every C# script under Assets/ with Roslyn and reports syntax errors.
//
// A syntax check only: the Unity assemblies are not available in CI, so names
// and types are not resolved. #if blocks are resolved with the symbols the
// project's editor version defines in the editor (UNITY_EDITOR, UNITY_5,
// UNITY_5_1, ...), so the parsed code is the code Unity compiled. The language
// version is C# 4, what the Mono compiler in Unity 5 accepts.
//
// Usage: dotnet run --project .github/unity-check/CSharpSyntax -- <project root>

using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;

var root = Path.GetFullPath(args.Length > 0 ? args[0] : ".");
var symbols = new List<string> { "UNITY_EDITOR", "UNITY_STANDALONE" };
var version = Regex.Match(
    File.ReadAllText(Path.Combine(root, "ProjectSettings", "ProjectVersion.txt")),
    @"m_EditorVersion: (\d+)\.(\d+)\.(\d+)");
if (version.Success)
{
    var (major, minor, patch) = (version.Groups[1].Value, version.Groups[2].Value, version.Groups[3].Value);
    symbols.Add($"UNITY_{major}");
    symbols.Add($"UNITY_{major}_{minor}");
    symbols.Add($"UNITY_{major}_{minor}_{patch}");
}

var options = new CSharpParseOptions(LanguageVersion.CSharp4, preprocessorSymbols: symbols);
var scripts = Directory
    .EnumerateFiles(Path.Combine(root, "Assets"), "*.cs", SearchOption.AllDirectories)
    .Order(StringComparer.Ordinal)
    .ToList();

var errors = 0;
foreach (var script in scripts)
{
    var relative = Path.GetRelativePath(root, script).Replace('\\', '/');
    var tree = CSharpSyntaxTree.ParseText(File.ReadAllText(script), options, relative);
    foreach (var diagnostic in tree.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error))
    {
        var position = diagnostic.Location.GetLineSpan().StartLinePosition;
        Console.WriteLine(
            $"::error file={relative},line={position.Line + 1},col={position.Character + 1}::{diagnostic.Id} {diagnostic.GetMessage()}");
        errors++;
    }
}

Console.WriteLine(
    $"Parsed {scripts.Count} C# scripts as C# 4 with symbols {string.Join(", ", symbols)}: {errors} error(s).");
return errors == 0 ? 0 : 1;
