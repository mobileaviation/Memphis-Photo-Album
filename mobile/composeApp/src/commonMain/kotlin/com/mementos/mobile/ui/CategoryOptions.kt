package com.mementos.mobile.ui

import com.mementos.mobile.api.Category
import com.mementos.mobile.api.CategoryTree

data class CategoryOption(
    val id: Int,
    val name: String,
    val depth: Int,
    val totalPhotos: Int,
) {
    val label: String get() = "— ".repeat(depth) + name
}

fun categoryOptions(tree: CategoryTree?): List<CategoryOption> {
    fun walk(nodes: List<Category>, depth: Int): List<CategoryOption> = nodes.flatMap { node ->
        listOf(CategoryOption(node.id, node.name, depth, node.totalPhotos)) +
            walk(node.children, depth + 1)
    }
    return walk(tree?.tree.orEmpty(), 0)
}
