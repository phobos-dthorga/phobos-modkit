namespace UnityEngine;
public struct Vector2 { public float x, y; public Vector2(float x, float y) { this.x = x; this.y = y; } }
public struct Rect { public Rect(float x, float y, float width, float height) { } public float width { get => 0f; set { } } }
public struct Color { public Color(float r, float g, float b) { } }
public enum TextAnchor { UpperLeft }
