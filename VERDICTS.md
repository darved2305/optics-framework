# Recorded JUnit verdicts

| Mode | Driver, runner and order | Exit | Logical cases |
| --- | --- | ---: | --- |
| baseline | [playwright-pytest-full](runs/baseline/playwright-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| baseline | [playwright-pytest-reverse](runs/baseline/playwright-pytest-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| baseline | [playwright-pytest-selected](runs/baseline/playwright-pytest-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| baseline | [playwright-test_runner-full](runs/baseline/playwright-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| baseline | [playwright-test_runner-reverse](runs/baseline/playwright-test_runner-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| baseline | [playwright-test_runner-selected](runs/baseline/playwright-test_runner-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| baseline | [selenium-pytest-full](runs/baseline/selenium-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| baseline | [selenium-pytest-reverse](runs/baseline/selenium-pytest-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| baseline | [selenium-pytest-selected](runs/baseline/selenium-pytest-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| baseline | [selenium-test_runner-full](runs/baseline/selenium-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| baseline | [selenium-test_runner-reverse](runs/baseline/selenium-test_runner-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| baseline | [selenium-test_runner-selected](runs/baseline/selenium-test_runner-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| isolated | [playwright-pytest-full](runs/isolated/playwright-pytest-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL |
| isolated | [playwright-pytest-reverse](runs/isolated/playwright-pytest-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| isolated | [playwright-pytest-selected](runs/isolated/playwright-pytest-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| isolated | [playwright-test_runner-full](runs/isolated/playwright-test_runner-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL |
| isolated | [playwright-test_runner-reverse](runs/isolated/playwright-test_runner-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| isolated | [playwright-test_runner-selected](runs/isolated/playwright-test_runner-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| isolated | [selenium-pytest-full](runs/isolated/selenium-pytest-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL |
| isolated | [selenium-pytest-reverse](runs/isolated/selenium-pytest-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| isolated | [selenium-pytest-selected](runs/isolated/selenium-pytest-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| isolated | [selenium-test_runner-full](runs/isolated/selenium-test_runner-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL |
| isolated | [selenium-test_runner-reverse](runs/isolated/selenium-test_runner-reverse/junit_output.xml) | 1 | Broken checkout: FAIL, Place order: PASS |
| isolated | [selenium-test_runner-selected](runs/isolated/selenium-test_runner-selected/junit_output.xml) | 1 | Broken checkout: FAIL |
| healthy | [playwright-pytest-full](runs/healthy/playwright-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| healthy | [playwright-test_runner-full](runs/healthy/playwright-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| healthy | [selenium-pytest-full](runs/healthy/selenium-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| healthy | [selenium-test_runner-full](runs/healthy/selenium-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| legacy | [playwright-pytest-full](runs/legacy/playwright-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| legacy | [playwright-test_runner-full](runs/legacy/playwright-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| legacy | [selenium-pytest-full](runs/legacy/selenium-pytest-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| legacy | [selenium-test_runner-full](runs/legacy/selenium-test_runner-full/junit_output.xml) | 0 | Place order: PASS, Broken checkout: PASS |
| repeat | [playwright-pytest-full](runs/repeat/playwright-pytest-full/junit_output.xml) | 1 | Place order [run 1]: PASS, Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Broken checkout [run 2]: FAIL, Place order [run 3]: PASS, Broken checkout [run 3]: FAIL |
| repeat | [playwright-test_runner-full](runs/repeat/playwright-test_runner-full/junit_output.xml) | 1 | Place order [run 1]: PASS, Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Broken checkout [run 2]: FAIL, Place order [run 3]: PASS, Broken checkout [run 3]: FAIL |
| repeat | [selenium-pytest-full](runs/repeat/selenium-pytest-full/junit_output.xml) | 1 | Place order [run 1]: PASS, Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Broken checkout [run 2]: FAIL, Place order [run 3]: PASS, Broken checkout [run 3]: FAIL |
| repeat | [selenium-test_runner-full](runs/repeat/selenium-test_runner-full/junit_output.xml) | 1 | Place order [run 1]: PASS, Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Broken checkout [run 2]: FAIL, Place order [run 3]: PASS, Broken checkout [run 3]: FAIL |
| pool | [playwright-test_runner-full](runs/pool/playwright-test_runner-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL, Place order: PASS, Broken checkout: FAIL |
| pool | [selenium-test_runner-full](runs/pool/selenium-test_runner-full/junit_output.xml) | 1 | Place order: PASS, Broken checkout: FAIL, Place order: PASS, Broken checkout: FAIL |
| pool-repeat | [playwright-test_runner-full](runs/pool-repeat/playwright-test_runner-full/junit_output.xml) | 1 | Place order [run 1]: PASS, Broken checkout [run 2]: FAIL, Place order [run 3]: PASS, Broken checkout [run 4]: FAIL, Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Broken checkout [run 3]: FAIL, Place order [run 4]: PASS |
| pool-repeat | [selenium-test_runner-full](runs/pool-repeat/selenium-test_runner-full/junit_output.xml) | 1 | Broken checkout [run 1]: FAIL, Place order [run 2]: PASS, Place order [run 3]: PASS, Broken checkout [run 4]: FAIL, Place order [run 1]: PASS, Broken checkout [run 2]: FAIL, Broken checkout [run 3]: FAIL, Place order [run 4]: PASS |
